# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Art/MakeStencil.py
"""抜いた所に絵の具を塗るステンシル（型紙）を作る。字の中の島が落ちないように、つなぎを自動で入れる"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import slab, t, vec


# ---------------------------------------------------------------- 絵柄: 大きさ s・残す幅 b から、抜く形（点の一覧）を返す
def _round(cx, cy, rx, ry, turn=0.0, n=40):
    c, s = math.cos(turn), math.sin(turn)
    spots = [(rx * math.cos(2 * math.pi * i / n), ry * math.sin(2 * math.pi * i / n)) for i in range(n)]
    return [(cx + x * c - y * s, cy + x * s + y * c) for x, y in spots]


def _turned(points, a):
    c, s = math.cos(a), math.sin(a)
    return [(x * c - y * s, x * s + y * c) for x, y in points]


def star(s, b):
    return [[((s / 2 if i % 2 == 0 else s * 0.2) * math.sin(math.pi * i / 5), (s / 2 if i % 2 == 0 else s * 0.2) * math.cos(math.pi * i / 5)) for i in range(10)]]


def heart(s, b):
    out = []
    for i in range(64):
        a = 2 * math.pi * i / 64
        out.append((16 * math.sin(a) ** 3 * s / 33, (13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a) + 2.5) * s / 33))
    return [out]


def sakura(s, b):
    """花びら5枚。先に切れ込みがあり、となりとの間は残す"""
    r = s / 2
    inside = b / 2 / math.sin(math.pi / 5) + 0.02 * s      # 中心に残す所
    lean, back = math.tan(math.pi / 5), b / 2 / math.cos(math.pi / 5)
    side = []
    for i in range(1, 25):                                  # 片側のふくらみ（3次のベジエ曲線）
        k = i / 24
        x = 3 * k * (1 - k) ** 2 * 0.62 + 3 * k * k * (1 - k) * 0.52 + k ** 3 * 0.11
        y = 3 * k * (1 - k) ** 2 * 0.40 + 3 * k * k * (1 - k) * 0.98 + k ** 3
        y = inside / r + (1 - inside / r) * y
        side.append((max(min(x * r, y * r * lean - back), 0.05), y * r))   # となりの花びらとの間に b だけ残す
    petal = [(0.0, inside)] + side + [(0.0, r * 0.84)] + [(-x, y) for x, y in reversed(side)]
    return [_turned(petal, 2 * math.pi * i / 5) for i in range(5)]


def leaf(s, b):
    """葉。まん中の葉脈を残して、左右に分ける"""
    out = []
    for sign in (1, -1):
        edge = [(sign * (b / 2 + 0.27 * s * math.sin(math.pi * (i / 24) ** 0.8)), s * (i / 24 - 0.5)) for i in range(25)]
        out.append(edge if sign > 0 else edge[::-1])
    return out


def paw(s, b):
    out = [_round(0, -s * 0.17, s * 0.25, s * 0.2)]
    for x, y, turn in ((-0.36, 0.08, 0.35), (-0.14, 0.31, 0.12), (0.14, 0.31, -0.12), (0.36, 0.08, -0.35)):
        out.append(_round(x * s, y * s, s * 0.09, s * 0.14, turn, 28))
    return out


def wave(s, b):
    """波（半円を重ねた形）"""
    out, wide = [], (s / 2 - 2 * b) / 3
    for i in range(3):
        big = s / 2 - i * (wide + b)
        small = big - wide
        arc = [(big * math.cos(math.pi * k / 32), big * math.sin(math.pi * k / 32) - s / 4) for k in range(33)]
        if small > 0.3:
            arc += [(small * math.cos(math.pi * k / 32), small * math.sin(math.pi * k / 32) - s / 4) for k in range(32, -1, -1)]
        out.append(arc)
    return out


def _shrink(tri, d):
    """三角形を、辺から d だけ内側へ縮める。なくなるときは None"""
    a, c, e = tri
    la, lc, le = math.dist(c, e), math.dist(e, a), math.dist(a, c)
    whole = la + lc + le
    center = ((la * a[0] + lc * c[0] + le * e[0]) / whole, (la * a[1] + lc * c[1] + le * e[1]) / whole)
    inner = abs((c[0] - a[0]) * (e[1] - a[1]) - (c[1] - a[1]) * (e[0] - a[0])) / whole
    k = 1 - d / inner
    return [(center[0] + (x - center[0]) * k, center[1] + (y - center[1]) * k) for x, y in tri] if k > 0.15 else None


def hemp(s, b):
    """麻の葉。六角形を18の三角に分け、線を残す"""
    out = []
    corner = [(s / 2 * math.sin(math.pi * i / 3), s / 2 * math.cos(math.pi * i / 3)) for i in range(6)]
    for i in range(6):
        p, q = corner[i], corner[(i + 1) % 6]
        middle = ((p[0] + q[0]) / 3, (p[1] + q[1]) / 3)
        for tri in (((0, 0), p, middle), (p, q, middle), (q, (0, 0), middle)):
            small = _shrink(tri, b / 2)
            if small:
                out.append(small)
    return out


def checks(s, b):
    """市松。1つの絵柄に四角2つ"""
    h = (s - b) / 2
    return [[(-s / 2, 0 + b / 2), (-s / 2 + h, b / 2), (-s / 2 + h, b / 2 + h), (-s / 2, b / 2 + h)],
            [(b / 2, -s / 2), (b / 2 + h, -s / 2), (b / 2 + h, -s / 2 + h), (b / 2, -s / 2 + h)]]


# (日本語, 英語, 絵柄, 横の間隔, 縦の間隔, 段ごとに半分ずらすか, 間隔の欄を使うか)。間隔は大きさ s の倍数
MOTIFS = (
    ("文字", "Text", None, 1, 1, False, False),
    ("星", "Star", star, 1, 1, False, True),
    ("ハート", "Heart", heart, 1, 1, False, True),
    ("桜", "Cherry blossom", sakura, 1, 1, True, True),
    ("葉", "Leaf", leaf, 0.62, 1, False, True),
    ("肉球", "Paw", paw, 1, 0.9, False, True),
    ("波", "Waves", wave, 1, 0.5, True, True),
    ("麻の葉", "Hemp leaf (asanoha)", hemp, math.sqrt(3) / 2, 0.75, True, False),
    ("市松", "Checks", checks, 1, 1, False, False),
)


def loops(v):
    """抜く形の一覧（文字以外）。全体の中央が原点"""
    _, _, motif, dx, dy, shift, spaced = MOTIFS[v["motif"]]
    gap = v["space"] if spaced else (v["bridge"] if motif is checks else 0.0)
    dx, dy = dx * v["size"] + gap, dy * v["size"] + gap
    unit = motif(v["size"], v["bridge"])
    out = []
    for row in range(v["rows"]):
        slide = dx / 2 if shift and row % 2 else 0.0
        for col in range(v["cols"]):
            out += [[(x + col * dx + slide, y - row * dy) for x, y in loop] for loop in unit]
    if not out:                 # 残す幅が広すぎて、抜く所がなくなった
        return []
    xs, ys = [p[0] for q in out for p in q], [p[1] for q in out for p in q]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    return [[(x - cx, y - cy) for x, y in loop] for loop in out]


def letters(v, thick):
    """文字の立体（板を突き抜ける厚み）の一覧。行ごとに並べる"""
    rows = [r for r in v["text"].replace("／", "/").split("/") if r.strip()]
    out = []
    for i, row in enumerate(rows):
        for solid in Kit.text_solids(row.strip(), 10000.0, v["size"], thick + 2, v["size"]):
            solid.translate(vec(0, -i * (v["size"] * 1.25), -1))
            out.append(solid)
    return out


def bounds(shapes):
    boxes = [s.BoundBox for s in shapes]
    return min(b.XMin for b in boxes), min(b.YMin for b in boxes), max(b.XMax for b in boxes), max(b.YMax for b in boxes)


def outline(cuts):
    """抜く形の輪郭を、上から見た線分の一覧にする"""
    out = []
    for c in cuts:
        top = c.BoundBox.ZMax
        for e in c.Edges:
            if e.BoundBox.ZMin < top - 1e-4:
                continue
            spots = [p.Point for p in e.Vertexes] if len(e.Vertexes) == 2 and "Line" in type(e.Curve).__name__ else e.discretize(12)
            out += [((a.x, a.y), (b.x, b.y)) for a, b in zip(spots, spots[1:])]
    return out


def nearest(island, islands, walls, bridge, thick):
    """小さい島から、抜く所をいちばん短くまたいで板に届く、つなぎの棒。見つからなければ None"""
    c = island.CenterOfMass
    reach = island.BoundBox.DiagonalLength + 60.0
    best = None
    for i in range(16):
        a = 2 * math.pi * i / 16
        dx, dy = math.cos(a), math.sin(a)
        hits = []
        for (ax, ay), (bx, by) in walls:                # 中心からまっすぐ進んだときに、輪郭を横切る距離
            p = (ax - c.x) * dy - (ay - c.y) * dx
            q = (bx - c.x) * dy - (by - c.y) * dx
            if (p >= 0) != (q >= 0):
                k = p / (p - q)
                far = (ax + (bx - ax) * k - c.x) * dx + (ay + (by - ay) * k - c.y) * dy
                if 0 < far < reach:
                    hits.append(far)
        hits.sort()
        spans = list(zip(hits[::2], hits[1::2]))        # 板から抜く所へ入り、また板へ出るまで
        if not spans or spans[0][0] < 0.01:
            continue
        begin, end = spans[0]
        for p, q in spans[1:]:                          # 板の細い所と、ほかの島は、またいで先まで延ばす
            x, y = c.x + dx * (end + 0.3), c.y + dy * (end + 0.3)
            other = any(b.BoundBox.XMin <= x <= b.BoundBox.XMax and b.BoundBox.YMin <= y <= b.BoundBox.YMax for b in islands if b is not island)
            if p > end + bridge and not other:
                break
            end = max(end, q)
        if best is None or end - begin < best[0] - 0.05:
            best = (end - begin, end, a)
    if best is None:
        return None
    bar = Part.makeBox(best[1] + bridge * 0.6, bridge, thick, vec(0, -bridge / 2, 0))
    bar.rotate(vec(0, 0, 0), vec(0, 0, 1), math.degrees(best[2]))
    bar.translate(vec(c.x, c.y, 0))
    return bar


def build(v, step=None):
    say = step or (lambda *_: None)
    thick = v["thick"]
    say(15, t("抜く形を作っています...", "Creating the openings..."))
    if v["motif"] == 0:
        cuts = letters(v, thick)
        if not cuts:
            raise ValueError(t("文字を入れてください。", "Please enter some text."))
    else:
        cuts = [Part.Face(Part.makePolygon([vec(x, y, -1) for x, y in q + q[:1]])).extrude(vec(0, 0, thick + 2)) for q in loops(v)]
    x0, y0, x1, y1 = bounds(cuts)
    edge = v["edge"]
    tab = 14.0 if v["hang"] else 0.0
    plate = slab(x0 - edge, y0 - edge, x1 - x0 + 2 * edge, y1 - y0 + 2 * edge + tab, thick, 5.0)
    if v["hang"]:
        plate = Kit.carve(plate, [Part.makeCylinder(3.0, thick + 2, vec((x0 + x1) / 2, y1 + edge + tab / 2, -1))])
    say(45, t("板を抜いています...", "Cutting the sheet..."))
    made = Kit.carve(plate, cuts)
    walls = outline(cuts) if v["motif"] == 0 else []
    for turn in range(4):                               # 宙に浮く島（「日」や「O」の中）があれば、つなぎを足す
        solids = sorted(made.Solids, key=lambda q: -q.Volume)
        if len(solids) == 1:
            break
        say(65 + 5 * turn, t("つなぎを入れています...", "Adding bridges..."))
        bars = []
        for island in solids[1:]:
            box = island.BoundBox
            if turn == 0 and island.Volume / thick < (6.5 * v["bridge"]) ** 2:      # 小さい島は、いちばん近い所へ1本だけ
                short = nearest(island, solids[1:], walls, v["bridge"], thick)
                if short is not None:
                    bars.append(short)
                    continue
            cx, cy = (box.XMin + box.XMax) / 2, (box.YMin + box.YMax) / 2           # 大きい島は、縦に字を通して上下で支える
            around = [c.BoundBox for c in cuts if c.BoundBox.XMin <= cx <= c.BoundBox.XMax and c.BoundBox.YMin <= cy <= c.BoundBox.YMax]
            low = min([b.YMin for b in around] or [box.YMin]) - 1.0
            high = max([b.YMax for b in around] or [box.YMax]) + 1.0
            bars.append(Part.makeBox(v["bridge"], high - low, thick, vec(cx - v["bridge"] / 2, low, 0)))
        made = Kit.join(made, bars)
    solids = sorted(made.Solids, key=lambda s: -s.Volume)
    if len(solids) > 1 and sum(s.Volume for s in solids[1:]) > 0.02:
        raise ValueError(t("つながらない所が残りました。残す幅を少し広げてみてください。", "Some pieces are not connected. Try a wider bridge."))
    return [("Stencil", t("ステンシル", "Stencil"), solids[0], (0.25, 0.65, 0.75))]


class StencilDialog(Kit.KitDialog):
    PICTURE = (430, 320)

    def __init__(self, parent=None):
        super(StencilDialog, self).__init__(t("ステンシル（型紙）作成", "Stencil Maker"), parent)
        en = 1 if t("", "en") else 0
        self.combo_motif = self.combo(t("抜く形:", "Design:"), [m[en] for m in MOTIFS], 3)
        self.line_text = self.line(t("文字:", "Text:"), t("「/」で改行できます", "Use / for a new line"), t("美術/ART", "ART"), 40)
        self.spin_size = self.spin(t("形・文字の大きさ:", "Design / letter size:"), 40.0, 8.0, 200.0, 1.0)
        self.spin_cols = self.whole(t("横に並べる数:", "Columns:"), 3, 1, 12)
        self.spin_rows = self.whole(t("縦に並べる数:", "Rows:"), 2, 1, 12)
        self.spin_space = self.spin(t("形と形の間:", "Spacing:"), 5.0, 1.0, 60.0, 1.0)
        self.spin_bridge = self.spin(t("残す幅（つなぎ）:", "Bridge width:"), 1.6, 0.8, 6.0, 0.2)
        self.spin_bridge.setToolTip(t("「日」や「O」の中が落ちないように残す線や、花びらの間の幅です。", "Width of the material kept so that inner parts do not fall out."))
        self.spin_edge = self.spin(t("まわりの余白:", "Margin:"), 12.0, 4.0, 60.0, 1.0)
        self.spin_thick = self.spin(t("板の厚み:", "Sheet thickness:"), 0.8, 0.4, 3.0, 0.1, " mm", 2)
        self.chk_hang = self.check(t("つり下げる穴を付ける", "Add a hanging hole"), False)
        self.start()

    def values(self):
        return {"motif": self.combo_motif.currentIndex(), "text": self.line_text.text(), "size": self.spin_size.value(),
                "cols": self.spin_cols.value(), "rows": self.spin_rows.value(), "space": self.spin_space.value(),
                "bridge": self.spin_bridge.value(), "edge": self.spin_edge.value(), "thick": self.spin_thick.value(),
                "hang": self.chk_hang.isChecked()}

    def status(self):
        v = self.values()
        text = v["motif"] == 0
        self.line_text.setEnabled(text)
        self.spin_cols.setEnabled(not text)
        self.spin_rows.setEnabled(not text)
        self.spin_space.setEnabled(MOTIFS[v["motif"]][6])
        notes, good = [], True
        lines = []
        if text:
            if not v["text"].replace("／", "/").replace("/", "").strip():
                good = False
                notes.append(t("文字を入れてください。", "Please enter some text."))
            lines.append(t("「日」や「O」のように中が落ちる字には、作るときに縦のつなぎが入ります。",
                           "Letters such as O get vertical bridges so that the inside stays in place."))
            if len(v["text"]) > 16:
                notes.append(t("字数が多いと、作るのに少し時間がかかります。", "Long text takes a little longer to create."))
            if v["size"] < 20:
                notes.append(t("小さい字は、線が細くて塗りにくいことがあります。", "Small letters may be hard to paint."))
        else:
            shapes = loops(v)
            if v["bridge"] > v["size"] * 0.12 or not shapes:
                good = False
                notes.append(t("大きさに比べて、残す幅が広すぎます。", "The bridge is too wide for this size."))
            else:
                xs, ys = [p[0] for q in shapes for p in q], [p[1] for q in shapes for p in q]
                wide = max(xs) - min(xs) + 2 * v["edge"]
                high = max(ys) - min(ys) + 2 * v["edge"] + (14 if v["hang"] else 0)
                lines.append(t(f"<b>板の大きさ: {wide:.0f} × {high:.0f} mm</b>", f"<b>Sheet: {wide:.0f} x {high:.0f} mm</b>"))
                if max(wide, high) > 250:
                    notes.append(t("大きいので、プリンターに乗るか確かめてください。", "Check that it fits your printer."))
                if len(shapes) > 700:
                    good = False
                    notes.append(t("数が多すぎます。並べる数を減らしてください。", "Too many openings. Reduce the rows or columns."))
        lines.append(t("紙や布に当て、スポンジや固めの筆に絵の具を少しだけ付けて、上からたたくように塗ります。",
                       "Hold it on paper or cloth and dab with a sponge or stiff brush using little paint."))
        if v["thick"] > 1.6:
            notes.append(t("厚いと、ふちに塗り残しが出やすくなります。0.6〜1.0 mm がおすすめです。", "Thick sheets leave unpainted edges. 0.6 to 1.0 mm is recommended."))
        return lines, notes, good

    def paint(self, painter, width, height):
        from Core.QtCompat import QtCore, QtGui
        v = self.values()
        ink = (225, 85, 120)
        if v["motif"] == 0:
            rows = [r.strip() for r in v["text"].replace("／", "/").split("/") if r.strip()]
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(QtGui.QBrush(QtGui.QColor(205, 230, 236)))
            painter.drawRoundedRect(QtCore.QRectF(10, 10, width - 20, height - 20), 12, 12)
            if not rows:
                return
            font = painter.font()
            font.setBold(True)
            most = max(sum(1.0 if ord(c) > 255 else 0.62 for c in r) for r in rows)
            font.setPixelSize(max(int(min((width - 60) / most, (height - 50) / len(rows) / 1.25)), 6))
            painter.setFont(font)
            painter.setPen(QtGui.QPen(QtGui.QColor(*ink)))
            painter.drawText(QtCore.QRectF(10, 10, width - 20, height - 20), QtCore.Qt.AlignCenter, "\n".join(rows))
            return
        if v["bridge"] > v["size"] * 0.12:
            return
        shapes = loops(v)
        if not shapes:
            return
        xs, ys = [p[0] for q in shapes for p in q], [p[1] for q in shapes for p in q]
        a, b, c, d = min(xs) - v["edge"], min(ys) - v["edge"], max(xs) + v["edge"], max(ys) + v["edge"] + (14 if v["hang"] else 0)
        place, k = Kit.fit([(a, b), (c, d)], width, height, 12)
        painter.setPen(QtGui.QPen(QtGui.QColor(90, 140, 155)))
        painter.setBrush(QtGui.QBrush(QtGui.QColor(205, 230, 236)))
        painter.drawRoundedRect(QtCore.QRectF(place((a, d)), place((c, b))), 5 * k, 5 * k)
        for loop in shapes[:700]:
            Kit.polygon(painter, place, loop, ink, None)
        if v["hang"]:
            painter.setBrush(QtGui.QBrush(QtGui.QColor(255, 255, 255)))
            painter.drawEllipse(place(((a + c) / 2, d - 7)), 3 * k, 3 * k)


class Tool_MakeStencil:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "art_stencil.png"), "MenuText": "ステンシル（型紙）作成",
                "ToolTip": "抜いた所に絵の具を塗る型紙を作ります。桜や麻の葉などの絵柄と、好きな文字が選べます。字の中が落ちないつなぎも自動で入ります"}

    def Activated(self):
        dlg = StencilDialog(FreeCADGui.getMainWindow())
        if not dlg.run():
            return
        v = dlg.values()
        Kit.create(t("ステンシル（型紙）作成", "Stencil Maker"), "Stencil", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeStencil", Tool_MakeStencil())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Music/MakeKalimba.py
"""金属の棒を弾いて鳴らすカリンバ（親指ピアノ）の、箱と留め具を作る。棒の長さは、音から計算して表にする"""
import math

import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.Sound as Sound
from Core.MakeKit import slab, t, vec

WALL, FLOOR, BOARD = 3.0, 2.4, 3.0      # 箱の壁・底・表の板の厚み
FRONT, BACK = 6.0, 4.0                  # 前と後ろの枕（棒を乗せる山）の高さ
CLAMP, TAIL = 16.0, 6.0                 # 前の枕から後ろの枕まで、その後ろへ出る長さ
BAR_W, BAR_H = 8.0, 8.0                 # 押さえの棒
BOLT, NUT = 3.4, 5.8                    # M3 のねじの穴と、ナットの二面幅


def order(count):
    """左から右への並び。いちばん低い音が中央で、左・右・左…と上がる"""
    places = [0]
    for i in range(1, count):
        places = [i] + places if i % 2 else places + [i]
    return places


def plan(v):
    notes = Sound.scale_notes(v["first"], v["scale"], v["count"])
    freqs = [Sound.frequency(n, v["a4"]) for n in notes]
    longs = [Sound.bar_length(f, v["metal"], v["thick"], v["round"]) for f in freqs]
    wide = v["thick"] if v["round"] else v["wide"]
    pitch = wide + v["gap"]
    places = order(v["count"])
    tines = [(notes[n], longs[n], (i - (v["count"] - 1) / 2) * pitch) for i, n in enumerate(places)]
    span = (v["count"] - 1) * pitch / 2 + wide / 2
    half = span + 17.0
    # ねじは両端と、棒の間に3本おきくらい。すき間がねじより狭いときは、両端だけ
    bolts = [-(span + 6.0), span + 6.0]
    if v["gap"] >= BOLT + 0.8 and v["count"] > 4:
        parts = max(int(round((v["count"] - 1) / 3)), 2)
        for k in range(1, parts):
            slot = round(k * (v["count"] - 1) / parts)
            place = slot - (v["count"] - 1) / 2            # 左右が同じになるように、中央から外側のすき間へ
            bolts.append((place + (0.5 if place > 0 else -0.5)) * pitch)
    longest = max(longs)
    return {"tines": tines, "wide": wide, "pitch": pitch, "half": half, "bolts": sorted(set(bolts)),
            "low": -(longest + 24.0), "high": CLAMP + TAIL + 8.0, "longest": longest}


def bolt_length(v):
    """ねじの長さ。市販の 5 mm きざみで、箱の底から出ない、いちばん長い物。M3 で手に入りやすい 50 mm まで（足りない分は、ナットの穴を深くする）"""
    return min(int(math.floor((stack_height(v) - 0.5) / 5.0) * 5), 50)


def stack_height(v):
    """箱の底から、押さえの棒の上面までの高さ"""
    return v["deep"] + BOARD + (FRONT + BACK) / 2 + v["thick"] + BAR_H


def nut_depth(v):
    """ナットの穴の深さ。ねじの先が、厚み 2.4 mm のナットを通り抜ける深さにする"""
    return stack_height(v) - bolt_length(v) + 2.9


def build(v, step=None):
    say = step or (lambda *_: None)
    p = plan(v)
    half, low, high, deep = p["half"], p["low"], p["high"], v["deep"]
    wide, long = 2 * half, high - low
    radius = min(12.0, half * 0.4)
    say(20, t("箱を作っています...", "Creating the box..."))
    box = slab(-half, low, wide, long, deep, radius)
    room = slab(-half + WALL, low + WALL, wide - 2 * WALL, long - 2 * WALL, deep, max(radius - WALL, 1.0))
    room.translate(vec(0, 0, FLOOR))
    block = Part.makeBox(wide, CLAMP + 4, deep * 2, vec(-half, -2, 0))         # 留め具の下は、くり抜かずに残す
    box = box.cut(room.cut(block))
    edge = [e for e in box.Edges if all(abs(q.Point.z) < 1e-6 for q in e.Vertexes)]
    box = Kit.soften(box, edge, 1.2, True)
    middle = CLAMP / 2
    tools = []
    for x in p["bolts"]:
        tools.append(Part.makeCylinder(BOLT / 2, deep + 2, vec(x, middle, -1)))
        r = NUT / math.sqrt(3)                      # ナットの入る六角の穴（底から）
        ring = [vec(x + r * math.cos(k * math.pi / 3), middle + r * math.sin(k * math.pi / 3), -1) for k in range(6)]
        tools.append(Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(0, 0, 1.0 + nut_depth(v))))
    box = Kit.carve(box, tools)

    say(45, t("表の板を作っています...", "Creating the sound board..."))
    board = slab(-half, low, wide, long, BOARD, radius)
    ridge = wide - 14.0
    parts = []
    for y, tall in ((0.0, FRONT), (CLAMP, BACK)):   # 上が丸い枕
        parts.append(Part.makeBox(ridge, 4.0, tall - 2.0 + 0.5, vec(-ridge / 2, y - 2.0, BOARD - 0.5)))
        parts.append(Part.makeCylinder(2.0, ridge, vec(-ridge / 2, y, BOARD + tall - 2.0), vec(1, 0, 0)))
    board = board.multiFuse(parts)
    hole = min(12.0, half * 0.3)
    tools = [Part.makeCylinder(BOLT / 2, BOARD + 2, vec(x, middle, -1)) for x in p["bolts"]]
    tools.append(Part.makeCylinder(hole, BOARD + 2, vec(0, -p["longest"] * 0.5, -1)))
    board = Kit.carve(board, tools)
    if v["label"]:
        say(60, t("音の名前を彫っています...", "Engraving the note names..."))
        marks = []
        for note, length, x in p["tines"]:
            for solid in Kit.text_solids(Sound.note_name(note, v["label"] == 1), p["pitch"] * 0.86, 5.0, 2.0, 5.0):
                solid.translate(vec(x, -length - 8.0, BOARD - 0.6))
                marks.append(solid)
        board = Kit.carve(board, marks)

    say(80, t("押さえの棒を作っています...", "Creating the clamp bar..."))
    reach = 2 * (max(p["bolts"]) + 6.0)
    side, top = BAR_W / 2, BAR_H - 2.0              # 断面を描いて、1回で押し出す（上が、ゆるい山形）
    profile = [("line", (-reach / 2, -side, 0)), ("line", (-reach / 2, side, 0)), ("line", (-reach / 2, side, top)),
               ("arc", (-reach / 2, 0, BAR_H), (-reach / 2, -side, top))]
    clamp = Kit.make_face(profile).extrude(vec(reach, 0, 0))
    clamp = Kit.carve(clamp, [Part.makeCylinder(BOLT / 2, BAR_H + 4, vec(x, 0, -2)) for x in p["bolts"]])
    wood, cream, dark, steel = (0.55, 0.34, 0.18), (0.9, 0.76, 0.54), (0.3, 0.2, 0.13), (0.75, 0.77, 0.8)
    if v["show"] == 0:                              # 印刷する向きに並べる
        board.translate(vec(wide + 10, 0, 0))
        clamp.translate(vec(0, low - 14, 0))             # 箱の手前。奥だと箱に隠れて見えない
        return [("Kalimba_Box", t("カリンバの箱", "Kalimba box"), box, wood), ("Kalimba_Board", t("カリンバの表の板", "Kalimba board"), board, cream),
                ("Kalimba_Clamp", t("カリンバの押さえ", "Kalimba clamp"), clamp, dark)]
    board.translate(vec(0, 0, deep))
    base = deep + BOARD
    tilt = math.degrees(math.atan2(FRONT - BACK, CLAMP))
    bars = []
    for note, length, x in p["tines"]:              # 前の枕を中心に、先が少し上がる
        whole = length + CLAMP + TAIL
        if v["round"]:
            bar = Part.makeCylinder(v["thick"] / 2, whole, vec(x, -length, v["thick"] / 2), vec(0, 1, 0))
        else:
            bar = Part.makeBox(p["wide"], whole, v["thick"], vec(x - p["wide"] / 2, -length, 0))
        bar.rotate(vec(0, 0, 0), vec(1, 0, 0), -tilt)
        bar.translate(vec(0, 0, base + FRONT))
        bars.append(bar)
    clamp.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
    clamp.translate(vec(0, middle, base + (FRONT + BACK) / 2 + v["thick"] + BAR_H))
    return [("Kalimba_Box", t("カリンバの箱", "Kalimba box"), box, wood), ("Kalimba_Board", t("カリンバの表の板", "Kalimba board"), board, cream),
            ("Kalimba_Clamp", t("カリンバの押さえ", "Kalimba clamp"), clamp, dark),
            ("Kalimba_Tines", t("金属の棒（印刷しません）", "Metal tines (do not print)"), Part.makeCompound(bars), steel)]


class KalimbaDialog(Kit.KitDialog):
    PICTURE = (430, 300)

    def __init__(self, parent=None):
        super(KalimbaDialog, self).__init__(t("カリンバ作成", "Kalimba Maker"), parent)
        en = 1 if t("", "en") else 0
        self.lowest = 55
        self.combo_scale = self.combo(t("音階:", "Musical scale:"), [s[en] for s in Sound.SCALES])
        self.combo_first = self.combo(t("いちばん低い音:", "Lowest note:"), [
            t(f"{Sound.note_name(n)}（{Sound.note_name(n, True)}）", f"{Sound.note_name(n)} ({Sound.note_name(n, True)})") for n in range(self.lowest, 80)], 5)
        self.spin_count = self.whole(t("棒の本数:", "Number of tines:"), 9, 3, 21, t(" 本", ""))
        self.heading(t("使う金属の棒", "Metal tines"))
        self.combo_metal = self.combo(t("材料:", "Material:"), [m[en] for m in Sound.METALS], 0)
        self.combo_shape = self.combo(t("形:", "Shape:"), [t("平たい板", "Flat strip"), t("丸い棒（自転車のスポークなど）", "Round rod (e.g. bicycle spoke)")])
        self.spin_thick = self.spin(t("板の厚み・棒の直径:", "Thickness / diameter:"), 1.0, 0.4, 4.0, 0.1, " mm", 2)
        self.spin_wide = self.spin(t("板の幅:", "Strip width:"), 5.0, 2.0, 12.0, 0.5)
        self.spin_gap = self.spin(t("棒と棒の間:", "Gap between tines:"), 4.5, 1.5, 12.0, 0.5)
        self.heading(t("箱", "Box"))
        self.spin_deep = self.spin(t("箱の深さ:", "Box depth:"), 25.0, 12.0, 60.0, 1.0)
        self.combo_label = self.combo(t("音の名前:", "Note names:"), [t("付けない", "None"), t("ドレミ", "Do re mi"), "C D E"], 2 if en else 1)
        self.combo_show = self.combo(t("並べ方:", "Layout:"), [t("印刷用に並べる", "Laid out for printing"), t("組み立てた形を見る", "Assembled view")])
        self.spin_a4 = self.spin(t("ラ（A4）の高さ:", "A4:"), 440.0, 415.0, 466.0, 1.0, " Hz")
        self.start()

    def values(self):
        return {"scale": self.combo_scale.currentIndex(), "first": self.lowest + self.combo_first.currentIndex(),
                "count": self.spin_count.value(), "metal": self.combo_metal.currentIndex(), "round": self.combo_shape.currentIndex() == 1,
                "thick": self.spin_thick.value(), "wide": self.spin_wide.value(), "gap": self.spin_gap.value(),
                "deep": self.spin_deep.value(), "label": self.combo_label.currentIndex(), "show": self.combo_show.currentIndex(),
                "a4": self.spin_a4.value()}

    def status(self):
        v = self.values()
        self.spin_wide.setEnabled(not v["round"])
        p = plan(v)
        lines = [t(f"<b>箱の大きさ: {2 * p['half']:.0f} × {p['high'] - p['low']:.0f} × {v['deep'] + BOARD:.0f} mm</b>",
                   f"<b>Box: {2 * p['half']:.0f} x {p['high'] - p['low']:.0f} x {v['deep'] + BOARD:.0f} mm</b>")]
        rows = "".join(
            f"<tr><td>{Sound.note_name(n)}</td><td>&nbsp;{Sound.note_name(n, True)}&nbsp;</td><td align='right'>&nbsp;{long:.1f} mm</td>"
            f"<td align='right'>&nbsp;&nbsp;<b>{math.ceil(long + CLAMP + TAIL):.0f} mm</b></td></tr>" for n, long, _ in p["tines"])
        lines.append("<table><tr><td></td><td></td><td>" + t("鳴る長さ", "Free length") + "</td><td>&nbsp;&nbsp;" + t("切る長さ", "Cut length")
                     + f"</td></tr>{rows}</table>")
        lines.append(t(f"上から順に、左から右へ並べます。別に用意する物: M3のねじ {bolt_length(v)} mm とナットを {len(p['bolts'])} 組、接着剤。",
                       f"The table runs left to right. You also need {len(p['bolts'])} M3 x {bolt_length(v)} mm bolts with nuts, and glue."))
        lines.append(t("箱に表の板を貼り、棒を並べて押さえをねじで締めます。音は、棒を前後にずらして合わせます（短くすると高くなります）。",
                       "Glue the board on the box and clamp the tines. Tune by sliding them: shorter is higher."))
        notes, good = [], True
        short = min(long for _, long, _ in p["tines"])
        if short < 12:
            good = False
            notes.append(t("短すぎて弾けない棒があります。低い音から始めるか、本数を減らすか、薄い板にしてください。",
                           "Some tines are too short to play. Lower the first note, use fewer tines or thinner metal."))
        elif short < 22:
            notes.append(t("いちばん短い棒は、指で弾きにくいかもしれません。", "The shortest tines may be hard to pluck."))
        if p["longest"] > 130:
            notes.append(t("棒がとても長くなります。薄い板にすると、短くできます。", "The tines are very long. Thinner metal makes them shorter."))
        if len(p["bolts"]) == 2 and v["count"] > 6:
            notes.append(t(f"棒の間が {BOLT + 0.8:.1f} mm より狭いので、ねじは両端だけです。中央がゆるいときは、間を広げてください。",
                           f"With gaps under {BOLT + 0.8:.1f} mm only the ends are bolted. Widen the gap if the middle is loose."))
        return lines, notes, good

    def paint(self, painter, width, height):
        from Core.QtCompat import QtGui
        v = self.values()
        p = plan(v)
        half, low, high = p["half"], p["low"], p["high"]
        place, k = Kit.fit([(-half, low), (half, high)], width, height, 12)
        Kit.polygon(painter, place, [(-half, low), (half, low), (half, high), (-half, high)], (232, 200, 150))
        painter.setBrush(QtGui.QBrush(QtGui.QColor(70, 45, 28)))
        hole = min(12.0, half * 0.3)
        painter.drawEllipse(place((0, -p["longest"] * 0.5)), hole * k, hole * k)
        w = p["wide"] / 2
        for y in (0, CLAMP):
            Kit.polygon(painter, place, [(-half + 7, y - 2), (half - 7, y - 2), (half - 7, y + 2), (-half + 7, y + 2)], (205, 168, 115), None)
        font = painter.font()
        font.setPixelSize(max(int(min(p["pitch"] * 0.55, 6.0) * k), 6))
        painter.setFont(font)
        for note, long, x in p["tines"]:
            Kit.polygon(painter, place, [(x - w, -long), (x + w, -long), (x + w, CLAMP + TAIL), (x - w, CLAMP + TAIL)], (185, 192, 202), (120, 126, 136))
            if v["label"]:
                spot = place((x, -long - 8))
                painter.setPen(QtGui.QPen(QtGui.QColor(90, 55, 30)))
                text = Sound.note_name(note, v["label"] == 1)
                painter.drawText(spot.x() - painter.fontMetrics().horizontalAdvance(text) / 2, spot.y() + font.pixelSize() * 0.4, text)
        reach = max(p["bolts"]) + 6
        Kit.polygon(painter, place, [(-reach, 4), (reach, 4), (reach, 12), (-reach, 12)], (92, 62, 40))
        painter.setBrush(QtGui.QBrush(QtGui.QColor(215, 218, 224)))
        for x in p["bolts"]:
            painter.drawEllipse(place((x, 8)), 2.6 * k, 2.6 * k)


class Tool_MakeKalimba:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "music_kalimba.png"), "MenuText": "カリンバ作成",
                "ToolTip": "金属の棒を親指で弾くカリンバの、箱と留め具を作ります。棒を切る長さは、音階と材料から計算して表にします"}

    def Activated(self):
        dlg = KalimbaDialog(FreeCADGui.getMainWindow())
        if not dlg.run():
            return
        v = dlg.values()
        Kit.create(t("カリンバ作成", "Kalimba Maker"), "Kalimba", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeKalimba", Tool_MakeKalimba())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Music/MakeKeyGuide.py
"""ピアノやキーボードの鍵盤の奥に立てる、音の名前の札を作る"""
import FreeCADGui
import Part

import Core.MakeKit as Kit
from Core.MakeKit import t, vec

NAMES = (("ド", "レ", "ミ", "ファ", "ソ", "ラ", "シ"), ("C", "D", "E", "F", "G", "A", "B"))
BLACK_AFTER = (0, 1, 3, 4, 5)           # 右どなりに黒鍵のある白鍵（ド・レ・ファ・ソ・ラ）
# 音ごとの色（ドから虹の順）
COLORS = ((0.86, 0.12, 0.16), (0.96, 0.52, 0.1), (0.95, 0.78, 0.1), (0.2, 0.65, 0.28), (0.12, 0.6, 0.82), (0.2, 0.3, 0.72), (0.55, 0.25, 0.65))
INK = (0.1, 0.1, 0.12)
RAISE = 0.8                             # 文字の出っ張り
STEP = 1.7                              # 五線の、1音分の高さ


def tongues(v):
    """1オクターブの中の、白鍵の奥の細い部分 [(左, 右), ...]"""
    white, black = v["octave"] / 7, v["black"]
    out = []
    for first, count, blacks in ((0, 3, 2), (3, 4, 3)):         # ド〜ミと、ファ〜シで、少し幅が違う
        tail = (count * white - blacks * black) / count
        for k in range(count):
            x = first * white + k * (tail + black)
            out.append((x, x + tail))
    return out


def plate_outline(v, last=False):
    """札の輪郭。左下が (0, 0) で、白鍵の上に乗る。last は、いちばん右のドだけの札"""
    white, slack = v["octave"] / 7, v["slack"]
    high = v["notch"] + v["band"] + (v["staff"] and staff_height() or 0.0)
    if last:
        right = white - slack
        return [(0.15, 0.0), (tongues(v)[0][1] - slack, 0.0), (tongues(v)[0][1] - slack, v["notch"]), (right, v["notch"]),
                (right, high), (0.15, high)], high
    path = [(0.15, 0.0)]
    spots = tongues(v)
    for k in BLACK_AFTER:
        left, right = spots[k][1] - slack, spots[k + 1][0] + slack
        path += [(left, 0.0), (left, v["notch"]), (right, v["notch"]), (right, 0.0)]
    return path + [(v["octave"] - 0.15, 0.0), (v["octave"] - 0.15, high), (0.15, high)], high


def staff_height():
    return STEP * 17


def staff_place(octave, k):
    """五線の下の線を 0 とした音の位置（1音で 1）。ト音記号は4・5、ヘ音記号は2・3のオクターブ。書けなければ None"""
    if octave in (4, 5):
        return (octave - 4) * 7 + k - 2
    if octave in (2, 3):
        return (octave - 2) * 7 + k - 4
    return None


def ledgers(place):
    """足りない線（加線）の位置"""
    return list(range(-2, place - 1, -2)) + list(range(10, place + 1, 2))


def staff_marks(v, octave, x0, keys):
    """五線と音符の形の一覧。座標は札の平面"""
    base = v["notch"] + v["band"] + STEP * 4.5
    white, thick = v["octave"] / 7, v["thick"]
    solids = []
    if staff_place(octave, 0) is None:
        return solids
    wide = white * len(keys)
    for n in range(5):
        solids.append(Part.makeBox(wide - 2.0, 0.5, RAISE, vec(x0 + 1.0, base + n * 2 * STEP - 0.25, thick)))
    for i, k in enumerate(keys):
        place = staff_place(octave, k)
        x, y = x0 + (i + 0.5) * white, base + place * STEP
        head = Part.makeCylinder(1.0, RAISE + 0.4, vec(0, 0, 0))
        grow = Kit.stretch(2.6, 1.55, 1.0)                  # 音符の玉は、横長の丸
        head = head.transformGeometry(grow)
        head.rotate(vec(0, 0, 0), vec(0, 0, 1), 18)
        head.translate(vec(x, y, thick))
        solids.append(head)
        for line in ledgers(place):
            solids.append(Part.makeBox(8.4, 0.5, RAISE, vec(x - 4.2, base + line * STEP - 0.25, thick)))
    return solids


def build(v, step=None):
    say = step or (lambda *_: None)
    white, thick = v["octave"] / 7, v["thick"]
    plates, inks = [], []
    colored = {k: [] for k in range(7)}
    pieces = [(n, False) for n in range(v["count"])] + ([(v["count"], True)] if v["last"] else [])
    row = 0.0
    for n, last in pieces:
        say(10 + 70 * n / len(pieces), t("札を作っています...", "Creating the guide..."))
        path, high = plate_outline(v, last)
        if n:
            row -= high + 6.0
        plate = Part.Face(Part.makePolygon([vec(x, y) for x, y in path + path[:1]])).extrude(vec(0, 0, thick))
        keys = (0,) if last else tuple(range(7))
        octave = v["first"] + n
        spots = tongues(v)
        items = []
        for i, k in enumerate(keys):
            center = (k + 0.5) * white
            left, right = spots[k][0] + v["slack"] + 1.0, spots[k][1] - v["slack"] - 1.0
            tile = Part.makeBox(right - left, v["notch"] - 3.0, 0.6, vec(left, 1.5, thick))      # 鍵盤のすぐ上の、色の目印
            colored[k].append(tile.translated(vec(0, row, 0)))
            middle = v["notch"] + v["band"] / 2
            words = [NAMES[v["name"]][k]] if v["name"] < 2 else [NAMES[0][k], NAMES[1][k]]
            for j, word in enumerate(words):
                tall = v["band"] * (0.68 if len(words) == 1 else 0.4)
                shift = 0.0 if len(words) == 1 else v["band"] * (0.22 if j == 0 else -0.24)
                for solid in Kit.text_solids(word, white * 0.78, tall, RAISE):
                    solid.translate(vec(center, middle + shift + row, thick))
                    colored[k].append(solid)
        if v["staff"]:
            items = staff_marks(v, octave, 0.0, keys)
            if items:
                ink = items[0].multiFuse(items[1:]).common(plate.translated(vec(0, 0, 0)).fuse(
                    Part.makeBox(v["octave"], high, RAISE + 1, vec(0, 0, thick))))
                inks.append(ink.translated(vec(0, row, 0)))
        plates.append(plate.translated(vec(0, row, 0)))
    say(85, t("色ごとにまとめています...", "Grouping by color..."))
    out = [(f"KeyGuide_{i + 1}", t(f"札 {i + 1}", f"Plate {i + 1}"), plate, (0.97, 0.97, 0.95)) for i, plate in enumerate(plates)]
    if v["rainbow"]:
        out += [(f"KeyGuide_{NAMES[1][k]}", t(f"文字 {NAMES[0][k]}", f"Text {NAMES[1][k]}"), Part.makeCompound(colored[k]), COLORS[k]) for k in range(7)]
    else:
        out.append(("KeyGuide_Text", t("文字", "Text"), Part.makeCompound([s for k in range(7) for s in colored[k]]), INK))
    if inks:
        out.append(("KeyGuide_Staff", t("五線と音符", "Staff and notes"), Part.makeCompound(inks), INK))
    return out


class KeyGuideDialog(Kit.KitDialog):
    PICTURE = (460, 230)

    def __init__(self, parent=None):
        super(KeyGuideDialog, self).__init__(t("鍵盤の音名ガイド作成", "Keyboard Note Guide Maker"), parent)
        en = 1 if t("", "en") else 0
        self.heading(t("鍵盤の寸法（定規で測ってください）", "Keyboard size (measure with a ruler)"))
        self.spin_octave = self.spin(t("ドから上のドまで:", "C to the next C:"), 164.5, 90.0, 180.0, 0.5)
        self.spin_octave.setToolTip(t("ドの左端から、1オクターブ上のドの左端まで。ふつうのピアノは164〜165 mm、ミニ鍵盤は小さくなります。",
                                      "From the left edge of C to the left edge of the next C. Pianos are 164 to 165 mm."))
        self.spin_black = self.spin(t("黒鍵の間隔に使う幅:", "Black key spacing width:"), 13.7, 6.0, 16.0, 0.1)
        self.spin_notch = self.spin(t("黒鍵の高さ（白鍵から上）:", "Black key height above white:"), 12.5, 5.0, 20.0, 0.5)
        self.spin_slack = self.spin(t("黒鍵とのすき間:", "Clearance to black keys:"), 1.0, 0.0, 3.0, 0.1)
        self.heading(t("札", "Guide"))
        self.combo_name = self.combo(t("名前:", "Names:"), [t("ドレミ", "Do re mi (Japanese)"), "C D E", t("ドレミと C D E", "Both")], 1 if en else 0)
        self.combo_first = self.combo(t("いちばん左のド:", "Leftmost C:"), [
            f"C{n}" + (t("（まん中のド）", " (middle C)") if n == 4 else "") for n in range(1, 8)], 3)
        self.spin_count = self.whole(t("オクターブの数:", "Octaves:"), 1, 1, 7)
        self.chk_last = self.check(t("いちばん右に、上のドも付ける", "Add the final high C"), True)
        self.chk_rainbow = self.check(t("音ごとに色を分ける（多色印刷・塗り分け用）", "One color per note"), True)
        self.chk_staff = self.check(t("五線譜の音符も付ける", "Add the notes on a staff"), True)
        self.spin_band = self.spin(t("名前の段の高さ:", "Height of the name row:"), 16.0, 8.0, 40.0, 1.0)
        self.spin_thick = self.spin(t("札の厚み:", "Thickness:"), 2.0, 1.0, 5.0, 0.2)
        self.start()

    def values(self):
        return {"octave": self.spin_octave.value(), "black": self.spin_black.value(), "notch": self.spin_notch.value() + 2.0,
                "slack": self.spin_slack.value(), "name": self.combo_name.currentIndex(), "first": self.combo_first.currentIndex() + 1,
                "count": self.spin_count.value(), "last": self.chk_last.isChecked(), "rainbow": self.chk_rainbow.isChecked(),
                "staff": self.chk_staff.isChecked(), "band": self.spin_band.value(), "thick": self.spin_thick.value()}

    def status(self):
        v = self.values()
        _, high = plate_outline(v)
        lines = [t(f"<b>1枚の大きさ: {v['octave']:.0f} × {high:.0f} × {v['thick'] + RAISE:.1f} mm</b>（{v['count']} 枚）",
                   f"<b>One plate: {v['octave']:.0f} x {high:.0f} x {v['thick'] + RAISE:.1f} mm</b> ({v['count']} plate(s))"),
                 t("寝かせて印刷し、鍵盤のいちばん奥、ふたの板に立てかけて使います。黒鍵は、切り欠きに入ります。",
                   "Print flat, then stand it at the back of the keys against the fallboard. Black keys fit into the notches."),
                 t("倒れるときは、はがせる両面テープでふたの板に留めてください。", "Use removable tape if it tends to fall.")]
        notes = []
        narrow = min(b - a for a, b in tongues(v)) - 2 * v["slack"]
        good = narrow >= 4.0
        if not good:
            notes.append(t("白鍵の間が狭すぎて作れません。寸法を測り直すか、すき間を小さくしてください。",
                           "The space between black keys is too narrow. Check the sizes or reduce the clearance."))
        elif abs(v["octave"] / 12 - v["black"]) > 3.0:
            notes.append(t("ドから上のドまでの長さに比べて、黒鍵の幅がふつうと違います。測った寸法を確かめてください。",
                           "The black key width is unusual for this octave length. Please check your measurements."))
        octaves = [v["first"] + n for n in range(v["count"] + (1 if v["last"] else 0))]
        if v["staff"] and any(staff_place(o, 0) is None for o in octaves):
            notes.append(t("五線譜は、C2〜C5 のオクターブだけに付きます（それより外は、線が多くなって読みにくいため）。",
                           "Staff notes are added only for octaves C2 to C5."))
        if octaves[-1] > 8:
            notes.append(t("ピアノの右端（C8）を越えます。", "This goes beyond the last piano key (C8)."))
        return lines, notes, good

    def paint(self, painter, width, height):
        from Core.QtCompat import QtCore, QtGui
        v = self.values()
        path, high = plate_outline(v)
        place, k = Kit.fit([(0, -16), (v["octave"], high)], width, height, 12)
        white = v["octave"] / 7
        for i in range(7):
            Kit.polygon(painter, place, [(i * white, -16), ((i + 1) * white, -16), ((i + 1) * white, 0), (i * white, 0)], (255, 255, 255), (170, 170, 170))
        spots = tongues(v)
        for i in BLACK_AFTER:
            a, b = spots[i][1], spots[i + 1][0]
            Kit.polygon(painter, place, [(a, -9), (b, -9), (b, v["notch"] - 2), (a, v["notch"] - 2)], (35, 35, 40), None)
        Kit.polygon(painter, place, path, (250, 249, 244))
        font = painter.font()
        font.setBold(True)
        for i in range(7):
            tone = tuple(int(c * 255) for c in (COLORS[i] if v["rainbow"] else INK))
            a, b = spots[i][0] + v["slack"] + 1, spots[i][1] - v["slack"] - 1
            Kit.polygon(painter, place, [(a, 1.5), (b, 1.5), (b, v["notch"] - 1.5), (a, v["notch"] - 1.5)], tone, None)
            words = [NAMES[v["name"]][i]] if v["name"] < 2 else [NAMES[0][i], NAMES[1][i]]
            painter.setPen(QtGui.QPen(QtGui.QColor(*tone)))
            for j, word in enumerate(words):
                tall = v["band"] * (0.68 if len(words) == 1 else 0.4)
                font.setPixelSize(max(int(min(tall, white * 0.78 / len(word) * 1.2) * k), 5))
                painter.setFont(font)
                y = v["notch"] + v["band"] / 2 + (0 if len(words) == 1 else v["band"] * (0.22 if j == 0 else -0.24))
                painter.drawText(QtCore.QRectF(place((i * white, y + v["band"] / 2)), place(((i + 1) * white, y - v["band"] / 2))),
                                 QtCore.Qt.AlignCenter, word)
        if v["staff"] and staff_place(v["first"], 0) is not None:
            base = v["notch"] + v["band"] + STEP * 4.5
            ink = QtGui.QPen(QtGui.QColor(30, 30, 35))
            painter.setPen(ink)
            painter.setBrush(QtGui.QBrush(QtGui.QColor(30, 30, 35)))
            for n in range(5):
                painter.drawLine(place((1, base + 2 * n * STEP)), place((v["octave"] - 1, base + 2 * n * STEP)))
            for i in range(7):
                spot = staff_place(v["first"], i)
                x = (i + 0.5) * white
                painter.drawEllipse(place((x, base + spot * STEP)), 2.5 * k, 1.6 * k)
                for line in ledgers(spot):
                    painter.drawLine(place((x - 4.2, base + line * STEP)), place((x + 4.2, base + line * STEP)))


class Tool_MakeKeyGuide:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "music_keyguide.png"), "MenuText": "鍵盤の音名ガイド作成",
                "ToolTip": "鍵盤の奥に立てる、ドレミの札を作ります。ピアノにもミニ鍵盤にも合わせられ、五線譜の音符も付けられます"}

    def Activated(self):
        dlg = KeyGuideDialog(FreeCADGui.getMainWindow())
        if not dlg.run():
            return
        v = dlg.values()
        Kit.create(t("鍵盤の音名ガイド作成", "Keyboard Note Guide Maker"), "KeyGuide", lambda step: build(v, step))


FreeCADGui.addCommand("Ring_MakeKeyGuide", Tool_MakeKeyGuide())

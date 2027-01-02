# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Tableware/MakeNoodleMachine.py
"""ハンドルを回すと麺が出てくる、ねじ式の製麺機。子どもの粘土遊び用と、調理用の寸法がある。動きはアニメーションで見られる

組み立てた形で考える。Z が上、台が z = 0。麺は z = FALL の口金から、下のどんぶりへ落ちる
"""
import json

import math

import time

import FreeCAD
import FreeCADGui
import Part

import Core.Charm as Charm
import Core.MakeKit as Kit
import Core.NoodleFlow as Flow
from Core.MakeKit import t, vec

CLAY, COOK = range(2)
READY, PRINT = range(2)
THIN, RAMEN, UDON, WIDE, STAR, THICK = range(6)
FALL = 72.0                                          # 口金の下の面から台まで
LEDGE, DIE, PRESS, NUT = 3.0, 4.0, 8.0, 12.0         # 口金をのせる縁・口金・押し板・ねじの通る天井の厚み
LEAD, DEEP, SHAFT = 8.0, 1.2, 7.0                    # 押しねじの1回転で進む長さ・山の深さの半分・太さの半分
CAP_LEAD, CAP_DEEP = 7.0, 1.0                        # ふたのねじ
COLORS = {"Stand": (0.95, 0.72, 0.30), "Barrel": (0.45, 0.72, 0.90), "Cap": (0.93, 0.50, 0.55), "Screw": (0.50, 0.78, 0.48), "Press": (0.98, 0.95, 0.88), "Die": (0.72, 0.62, 0.88)}
#           壁 すき間 ねじのすき間
SETTING = ((3.0, 0.35, 0.40), (4.0, 0.40, 0.45))


def die_names():
    return [t("細い丸（そうめん風）", "Thin round"), t("ラーメン", "Ramen"), t("うどん", "Udon"), t("きしめん", "Wide flat"), t("ぎざぎざの星", "Ridged star"), t("太い丸", "Thick round")]


def strand(kind, k=1.0):
    """麺1本の断面の輪郭（中央が原点）。k = 太さの倍率"""
    if kind in (THIN, THICK):
        r = (1.0 if kind == THIN else 2.5) * k
        return Kit.circle(0, 0, r, 16)
    if kind == STAR:
        return [((2.6 if i % 2 == 0 else 1.7) * k * math.cos(math.pi * i / 6), (2.6 if i % 2 == 0 else 1.7) * k * math.sin(math.pi * i / 6)) for i in range(12)]
    a, b = {RAMEN: (1.2, 1.2), UDON: (2.0, 2.0), WIDE: (4.5, 1.1)}[kind]
    return [(x * k, y * k) for x, y in ((-a, -b), (a, -b), (a, b), (-a, b))]


def pattern(kind, k, room):
    """口金の穴の中心。room = 穴を置ける円の半径"""
    shape = strand(kind, k)
    wide, deep, gap = max(p[0] for p in shape) * 2, max(p[1] for p in shape) * 2, 1.8 if kind in (THIN, RAMEN) else 2.2
    a, b = wide + gap, deep + gap
    best = []
    for shift in (0.0, 0.5):                         # まん中に穴を置くか、置かないか。多いほうにする
        for lift in (0.0, 0.5):
            spots = []
            m, n = int(room / a) + 2, int(room / b) + 2
            for j in range(-n, n + 1):
                for i in range(-m, m + 1):
                    x = (i + shift + (0.5 if j % 2 and kind in (THIN, THICK, STAR) else 0.0)) * a
                    y = (j + lift) * b * (0.9 if kind in (THIN, THICK, STAR) and a * 0.5 > 0.44 * b else 1.0)
                    if all(math.hypot(x + p, y + q) <= room for p, q in shape):
                        spots.append((x, y))
            if len(spots) > len(best):
                best = spots
    return best


def plan(v):
    p = dict(v)
    wall, clear, loose = SETTING[v["use"]]
    p["wall"], p["clear"], p["loose"] = wall, clear, loose
    p["R"] = v["bore"] / 2 + wall                    # 筒の外の半径
    p["zd"] = FALL + LEDGE + DIE                     # 生地の底
    p["zt"] = p["zd"] + v["dough"] + PRESS + 2       # 筒の上の端
    p["zh"] = p["zt"] + NUT + v["dough"] + 3         # ハンドルの下の面（始まり）
    p["high"] = p["zh"] + 10
    p["side"] = 2 * p["R"] + 36                      # 台の板の1辺
    p["leg"] = p["side"] / 2 - 9
    p["cap"] = (p["R"] + 0.8 + CAP_DEEP + loose + 3.4) / math.cos(math.pi / 12)
    p["room"] = v["bore"] / 2 - 2.5 - 1.2
    p["shape"] = strand(v["die"], v["fat"])
    p["holes"] = pattern(v["die"], v["fat"], p["room"])
    p["one"] = Charm.area(Charm.polygon(p["shape"]))
    p["volume"] = math.pi * (v["bore"] / 2) ** 2 * v["dough"]
    p["length"] = p["volume"] / max(len(p["holes"]) * p["one"], 1e-6)     # 麺1本の長さ
    p["turns"] = v["dough"] / LEAD
    return p


# ---------------------------------------------------------------- 部品
def twist(radius, deep, lead, z0, z1, step=10):
    """丸いねじ。円を、中心をずらして回しながら積み上げた形（右ねじ）"""
    n = max(4, int(math.ceil((z1 - z0) / lead * step)))
    rings = []
    for i in range(n + 1):
        z = z0 + (z1 - z0) * i / n
        a = 2 * math.pi * z / lead
        cx, cy = deep * math.cos(a), deep * math.sin(a)
        rings.append([vec(cx + radius * math.cos(math.pi * j / 12), cy + radius * math.sin(math.pi * j / 12), z) for j in range(24)])
    return Kit.skin(rings, math.pi * radius ** 2 * (z1 - z0))


def turned(side):
    """(半径, 高さ) の輪郭を回した立体"""
    ring = [vec(x, 0, z) for x, z in side]
    return Part.Face(Part.makePolygon(ring + ring[:1])).revolve(vec(0, 0, 0), vec(0, 0, 1), 360)


def tabs(R, z, grow):
    """筒が回らないようにする、2つの出っ張り（筒と、台の切り欠きに使う）"""
    out = []
    w = 4 + grow
    for s in (-1, 1):
        ring = [vec(s * x, -w, z + h) for x, h in ((R - 0.5, -9.5 - 1.5 * grow), (R + 9 + grow, -1.5 * grow), (R + 9 + grow, 4 if not grow else 8), (R - 0.5, 4 if not grow else 8))]
        out.append(Part.Face(Part.makePolygon(ring + ring[:1])).extrude(vec(0, 2 * w, 0)))
    return out


def stand(p):
    R, top, c = p["R"], FALL + 20, p["clear"]
    S = p["side"]
    plate = Kit.slab(-S / 2, -S / 2, S, S, 10, 10).translated(vec(0, 0, top - 10))
    legs = [Part.makeCylinder(6.5, top - 9, vec(x * p["leg"], y * p["leg"], 0)) for x in (-1, 1) for y in (-1, 1)]
    hole = turned([(0, top - 11), (R + c, top - 11), (R + c, top - 6), (R + 6 + c, top), (R + 6 + c, top + 1), (0, top + 1)])
    return Kit.carve(Kit.join(plate, legs), [hole] + tabs(R, top, c))


def barrel(p):
    R, low, top, seat, c = p["R"], FALL, p["zt"], FALL + 20, p["clear"]
    side = [(0, low), (R - 1, low), (R, low + 1), (R, seat - 6), (R + 6, seat), (R + 6, seat + 4), (R, seat + 4), (R, top - 16), (R + 2.2, top - 13.8), (R + 2.2, top - 13.4), (R - 0.5, top - 13.4), (R - 0.5, top - 0.5), (0, top - 0.5)]
    body = Kit.join(turned(side), tabs(R, seat, 0) + [twist(R + 0.8, CAP_DEEP, CAP_LEAD, top - 14, top)])
    r = p["bore"] / 2
    return Kit.carve(body, [turned([(0, low - 1), (r - 2.5, low - 1), (r - 2.5, low + LEDGE), (r, low + LEDGE), (r, top + 1), (0, top + 1)])])


def cap(p):
    top = p["zt"]
    body = Kit.plate([(p["cap"] * math.cos(math.pi * i / 6), p["cap"] * math.sin(math.pi * i / 6)) for i in range(12)], NUT + 12.5, top - 12.5)
    wide = twist(p["R"] + 0.8 + p["loose"], CAP_DEEP, CAP_LEAD, top - 13.5, top)
    nut = twist(SHAFT + p["loose"], DEEP, LEAD, top - 0.5, top + NUT + 1)
    return Kit.carve(Kit.carve(body, [wide]), [nut])


def screw(p):
    low = p["zt"] - 2                                # 押し板の上の面（始まり）
    body = twist(SHAFT, DEEP, LEAD, low + 0.5, p["zh"] + 1)
    tip = turned([(0, low - 2.8), (3.2, low - 2.8), (4.6, low - 1.4), (4.6, low + 1.5), (0, low + 1.5)])
    end, a = p["bar"] / 2, math.sqrt(13 ** 2 - 9 ** 2)                    # まん中は半径13の丸、両端も丸い
    bar = Charm.flat([("line", (-end + 9, -9)), ("line", (-a, -9)), ("arc", (0, -13), (a, -9)), ("line", (end - 9, -9)), ("arc", (end, 0), (end - 9, 9)),
                      ("line", (a, 9)), ("arc", (0, 13), (-a, 9)), ("line", (-end + 9, 9)), ("arc", (-end, 0), (-end + 9, -9))], [], 10, p["zh"])
    return Kit.join(bar, [body, tip])


def press(p):
    low, r = p["zd"] + p["dough"], p["bore"] / 2 - p["clear"]
    return turned([(0, low), (r - 0.8, low), (r, low + 0.8), (r, low + PRESS - 0.8), (r - 0.8, low + PRESS), (5.6, low + PRESS), (4.2, low + PRESS - 3), (0, low + PRESS - 3)])


def die(p, kind):
    r = p["bore"] / 2 - p["clear"]
    shape = strand(kind, p["fat"])
    spots = pattern(kind, p["fat"], p["room"])
    if kind in (THIN, THICK):
        holes = [("round", x, y, max(q[0] for q in shape)) for x, y in spots]
    else:
        holes = [Charm.polygon([(x + a, y + b) for a, b in shape]) for x, y in spots]
    return Charm.flat(("round", 0, 0, r), holes, DIE, FALL + LEDGE)


def build(v, step=None):
    p = plan(v)
    tell = step or (lambda n: None)
    names = {"Stand": t("台", "Stand"), "Barrel": t("筒", "Barrel"), "Cap": t("ふた", "Cap"), "Screw": t("ハンドルと押しねじ", "Handle and screw"), "Press": t("押し板", "Press plate"), "Die": t("口金", "Die")}
    made = []
    for n, (key, work) in enumerate((("Stand", stand), ("Barrel", barrel), ("Cap", cap), ("Screw", screw), ("Press", press), ("Die", lambda q: die(q, q["die"])))):
        made.append([key, names[key] if key != "Die" else f"{names[key]} {die_names()[v['die']]}", work(p)])
        tell(10 + 13 * n)
    far = p["side"] / 2 + 12 + v["bore"] / 2
    if v["lay"] == PRINT:                            # どれも支えなしで印刷できる向きに、並べて置く
        flip = {"Stand", "Cap", "Screw"}
        gap, x = 8.0, 0.0
        wide = {"Stand": p["side"], "Barrel": 2 * p["R"] + 18, "Cap": 2 * p["cap"], "Screw": 28.0, "Press": v["bore"], "Die": v["bore"]}
        for one in made:
            key, _label, shape = one
            if key in flip:
                shape.rotate(vec(0, 0, 0), vec(1, 0, 0), 180)
            low = {"Stand": -(FALL + 20), "Barrel": FALL, "Cap": -(p["zt"] + NUT), "Screw": -p["high"], "Press": p["zd"] + v["dough"], "Die": FALL + LEDGE}[key]
            if key == "Screw":
                shape.rotate(vec(0, 0, 0), vec(0, 0, 1), 90)
            shape.translate(vec(x + wide[key] / 2, 0, -low))
            x += wide[key] + gap
        far = x + v["bore"] / 2
    if v["every"]:
        for n, kind in enumerate(k for k in range(6) if k != v["die"]):
            shape = die(p, kind)
            shape.translate(vec(far + (n % 2) * (v["bore"] + 6), (n // 2 - 1) * (v["bore"] + 6), -(FALL + LEDGE)))
            made.append([f"Die{kind + 1}", f"{names['Die']} {die_names()[kind]}", shape])
    return [("Noodle" + key, label, shape, COLORS.get(key, COLORS["Die"])) for key, label, shape in made]


# ---------------------------------------------------------------- アニメーション
_open = []                                           # 開いている動きの窓


class NoodlePlayer(Kit.TranslatedDialog):
    """再生ボタンを押すと、ハンドルが回って麺が出てくる"""
    def __init__(self, doc, group, v, parent=None):
        super(NoodlePlayer, self).__init__(parent)
        self.doc, self.group, self.v, self.p = doc.Name, group.Name, v, plan(v)
        self.now, self.clock, self.flow, self.kept = 0.0, time.monotonic(), None, {}
        self.setWindowTitle(t("製麺機の動き", "Noodle machine in motion"))
        self.setWindowFlags(Kit.QtCore.Qt.Window | Kit.QtCore.Qt.WindowStaysOnTopHint)
        box = Kit.QtWidgets.QVBoxLayout(self)
        self.lbl = Kit.QtWidgets.QLabel()
        box.addWidget(self.lbl)
        self.btn_play = Kit.QtWidgets.QPushButton()
        self.btn_play.setStyleSheet("background-color: #007ACC; color: white; font-weight: bold; font-size: 12pt; padding: 12px;")
        self.btn_play.clicked.connect(lambda *_a: self.toggle())
        box.addWidget(self.btn_play)
        self.bar = Kit.QtWidgets.QSlider(Kit.QtCore.Qt.Horizontal)
        self.bar.setRange(0, 1000)
        self.bar.valueChanged.connect(self.drag)
        box.addWidget(self.bar)
        form = Kit.QtWidgets.QFormLayout()
        box.addLayout(form)
        self.combo_speed = Kit.QtWidgets.QComboBox()
        self.combo_speed.addItems([t("ゆっくり", "Slow"), t("ふつう", "Normal"), t("はやい", "Fast")])
        self.combo_speed.setCurrentIndex(1)
        form.addRow(t("速さ:", "Speed:"), self.combo_speed)
        self.combo_color = Kit.QtWidgets.QComboBox()
        self.combo_color.addItems([t("カラフルな粘土", "Colorful clay"), t("たまご色", "Egg yellow"), t("うどんの白", "Udon white"), t("そばの色", "Soba brown")])
        self.combo_color.setCurrentIndex(0 if v["use"] == CLAY else 1)
        self.combo_color.currentIndexChanged.connect(lambda *_a: self.recolor())
        form.addRow(t("麺の色:", "Noodle color:"), self.combo_color)
        self.chk_clear = Kit.QtWidgets.QCheckBox(t("筒を透かして、中を見る", "See through the barrel"))
        self.chk_clear.setChecked(True)
        self.chk_clear.toggled.connect(lambda *_a: self.clear())
        box.addWidget(self.chk_clear)
        btn_close = Kit.QtWidgets.QPushButton(t("閉じる", "Close"))
        btn_close.clicked.connect(self.reject)
        box.addWidget(btn_close)
        self.timer = Kit.QtCore.QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.tick)
        self.parts = {}
        for o in group.Group:
            for key in ("Barrel", "Screw", "Press"):
                if o.Name.startswith("Noodle" + key):
                    self.parts[key] = o.Name
                    self.kept[key] = (FreeCAD.Placement(o.Placement), getattr(getattr(o, "ViewObject", None), "Transparency", 0))
        self.words()
        self.start()

    # -------- 絵を足す・片付ける
    def start(self):
        try:
            self.flow = Flow.Scene(FreeCADGui.getDocument(self.doc).ActiveView, self.p, FALL + LEDGE, self.combo_color.currentIndex())
        except Exception as e:                       # 3D の画面がないとき
            FreeCAD.Console.PrintWarning(f"Noodle: {e}\n")
        self.clear()
        self.show_at(0.0)

    def finish(self):
        """機械を元の形にもどし、麺の絵を消す"""
        self.timer.stop()
        if self.flow is not None:
            self.flow.close()
            self.flow = None
        for key, (place, clear) in self.kept.items():
            o = self.part(key)
            if o is not None:
                o.Placement = place
                o.purgeTouched()
                if getattr(o, "ViewObject", None) is not None:
                    o.ViewObject.Transparency = clear
        self.kept = {}
        if self in _open:
            _open.remove(self)

    def part(self, key):
        if self.doc not in FreeCAD.listDocuments() or key not in self.parts:
            return None
        return FreeCAD.getDocument(self.doc).getObject(self.parts[key])

    def clear(self):
        o = self.part("Barrel")
        if o is not None and getattr(o, "ViewObject", None) is not None:
            o.ViewObject.Transparency = 75 if self.chk_clear.isChecked() else self.kept["Barrel"][1]

    def recolor(self):
        if self.flow is not None:
            self.flow.paint(self.combo_color.currentIndex())

    # -------- 動かす
    def words(self):
        p = self.p
        long_ = p["length"] * self.now
        self.btn_play.setText(t("⏸ 一時停止", "⏸ Pause") if self.timer.isActive() else t("▶ もう一度", "▶ Play again") if self.now >= 1 else t("▶ 再生", "▶ Play"))
        self.lbl.setText("<b>" + t(f"麺 {len(p['holes'])} 本　長さ {long_ / 10:.1f} cm", f"{len(p['holes'])} noodles, {long_ / 10:.1f} cm long") + "</b><br>"
                         + t(f"ハンドル {p['turns'] * self.now:.1f} 回転", f"Handle: {p['turns'] * self.now:.1f} turns"))

    def toggle(self):
        if self.timer.isActive():
            self.timer.stop()
        else:
            if self.now >= 1:
                self.now = 0.0
            self.clock = time.monotonic()
            self.timer.start()
        self.words()

    def drag(self, value):
        """つまみを動かして、好きな所を見る"""
        if abs(value / 1000 - self.now) > 0.0011:
            self.show_at(value / 1000)

    def tick(self):
        if self.part("Screw") is None:               # 図面を閉じた、または「元に戻す」で消えた
            self.reject()
            return
        now = time.monotonic()                       # 絵を描くのが遅いパソコンでも、同じ時間で終わるようにする
        past, self.clock = min(now - self.clock, 0.2), now
        self.show_at(min(1.0, self.now + past / (26, 13, 6)[self.combo_speed.currentIndex()]))
        if self.now >= 1:
            self.timer.stop()
            self.words()

    def show_at(self, now):
        """now = 0（始まり）～ 1（生地がなくなった所）"""
        self.now = now
        down = self.v["dough"] * now
        for key in ("Screw", "Press"):
            o = self.part(key)
            if o is not None:
                turn = FreeCAD.Placement(vec(0, 0, -down), FreeCAD.Rotation(vec(0, 0, 1), -360.0 * down / LEAD if key == "Screw" else 0.0))
                o.Placement = turn.multiply(self.kept[key][0])
        if self.flow is not None:
            self.flow.show(now)
        self.bar.blockSignals(True)
        self.bar.setValue(int(round(now * 1000)))
        self.bar.blockSignals(False)
        self.words()

    def check_play(self):
        """自動点検のとき: 途中と終わりの形を出す"""
        for now in (0.05, 0.3, 0.7, 1.0, 0.6):
            self.show_at(now)
        return self.flow is not None

    def reject(self):                                # Esc キーでは closeEvent が呼ばれない
        self.finish()
        super(NoodlePlayer, self).reject()

    def closeEvent(self, event):
        self.finish()
        event.accept()


def play(group, v):
    while _open:
        _open[0].reject()
    player = NoodlePlayer(group.Document, group, v, FreeCADGui.getMainWindow())
    _open.append(player)
    player.show()
    return player


def chosen():
    """選んである製麺機。(入れ物, 寸法)"""
    for o in FreeCADGui.Selection.getSelection():
        for one in [o] + list(getattr(o, "InList", [])):
            data = getattr(one, "NoodleData", "")
            if data:
                return one, json.loads(data)
    return None, None


class NoodleDialog(Kit.KitDialog):
    PICTURE = (360, 390)

    def __init__(self, parent=None):
        super(NoodleDialog, self).__init__(t("製麺機作成", "Noodle Maker"), parent)
        self.combo_use = self.combo(t("使い方:", "Use:"), [t("子どもの粘土遊び", "Play dough for children"), t("調理（食品用の材料で作る場合）", "Cooking (only if made from food-safe material)")])
        self.combo_die = self.combo(t("麺の形:", "Noodle shape:"), die_names(), UDON)
        self.spin_fat = self.spin(t("麺の太さの倍率:", "Noodle thickness scale:"), 1.0, 0.8, 1.6, 0.05, " ×", 2)
        self.chk_every = self.check(t("ほかの形の口金も、全部作る", "Also make all the other dies"), True)
        self.spin_bore = self.spin(t("筒の内径:", "Inner diameter of the barrel:"), 32, 24, 50, 1)
        self.spin_dough = self.spin(t("入る生地の高さ:", "Dough height:"), 45, 30, 90, 5)
        self.spin_bar = self.spin(t("ハンドルの長さ:", "Handle length:"), 100, 70, 180, 5)
        self.combo_lay = self.combo(t("置き方:", "Layout:"), [t("組み立てた形（動きを見る）", "Assembled (watch it move)"), t("並べて置く（印刷用）", "Laid out for printing")])
        self.combo_use.currentIndexChanged.connect(self.pick_use)
        self.start()

    def pick_use(self, *_args):
        cook = self.combo_use.currentIndex() == COOK
        self.spin_bore.setValue(40 if cook else 32)
        self.spin_bar.setValue(140 if cook else 100)

    def values(self):
        return {"use": self.combo_use.currentIndex(), "die": self.combo_die.currentIndex(), "fat": self.spin_fat.value(), "every": self.chk_every.isChecked(), "bore": self.spin_bore.value(), "dough": self.spin_dough.value(),
                "bar": self.spin_bar.value(), "lay": self.combo_lay.currentIndex()}

    def status(self):
        v = self.values()
        p = plan(v)
        n = len(p["holes"])
        lines = ["<b>" + t(f"約 {p['length'] / 10:.0f} cm の麺が、{n} 本出てきます", f"Makes {n} noodles, about {p['length'] / 10:.0f} cm long") + "</b>",
                 t(f"入る生地: 約 {p['volume'] / 1000:.0f} mL　ハンドル: 約 {p['turns']:.0f} 回転", f"Dough: about {p['volume'] / 1000:.0f} mL. Handle: about {p['turns']:.0f} turns."),
                 t(f"高さ {p['high']:.0f} mm・台 {p['side']:.0f} mm 角。下にどんぶりを置けます。", f"{p['high']:.0f} mm high on a {p['side']:.0f} mm square stand, with room for a bowl below."),
                 t("使い方: 口金を筒に落とす → 生地を入れる → 押し板をのせる → ふたを閉める → ハンドルを右へ回す", "How to use: drop the die into the barrel, add dough, put the press plate on top, screw on the cap, then turn the handle clockwise.")]
        notes, good = [], n > 0
        if not good:
            notes.append(t("この太さでは、口金に穴が入りません。筒を太くするか、麺を細くしてください。", "No holes fit in the die. Use a wider barrel or thinner noodles."))
        if v["lay"] == READY:
            lines.append(t("作ったあとに、再生ボタンの窓が開きます。", "A window with a Play button opens after it is made."))
        if v["use"] == CLAY:
            notes.append(t("粘土は、やわらかくこねてから入れてください。小さい子は、大人といっしょに使ってください。一度でも粘土に使った物は、食べ物には使わないでください。", "Knead the clay until soft first. Small children should use it with an adult. Never use it for food once clay has been in it."))
        else:
            notes.append("<b>" + t("家庭用の3Dプリンターで作った物は、積み重ねのすき間に生地や菌が残るので、食べ物には向きません。生地にふれる筒・押し板・口金は、食品に使えるステンレスや樹脂で、作ってくれる業者などに頼んでください。",
                                   "Parts from a home 3D printer trap dough and bacteria between the layers and are not suitable for food. Have the barrel, press plate and dies made in food-safe stainless steel or plastic, for example by a manufacturing service.") + "</b>")
            notes.append(t("強さは計算していません。ラーメンのような固い生地では、強い力がかかって壊れることがあります。やわらかめの生地で試し、使うたびに全部ばらして洗い、よく乾かしてください。麺は必ずゆでてください。",
                           "The strength has not been calculated. Stiff dough such as ramen needs a lot of force and may break it, so start with soft dough. Take it apart, wash and dry it after every use, and always boil the noodles."))
        return lines, notes, good

    def paint(self, painter, width, height):
        """まん中で切った絵。麺が出ている途中"""
        p = plan(self.values())
        now = 0.35
        down = p["dough"] * now
        R, r, s = p["R"], p["bore"] / 2, p["side"] / 2
        far = max(s, p["bar"] / 2) + 4
        place, _k = Kit.fit([(-far, -4), (far, p["high"] + 2)], width, height, 10)

        def both(points, color):
            Kit.polygon(painter, place, points, color)
            Kit.polygon(painter, place, [(-x, z) for x, z in points], color)
        tone = {k: tuple(int(255 * c) for c in v) for k, v in COLORS.items()}
        both([(p["leg"] - 6.5, 0), (p["leg"] + 6.5, 0), (p["leg"] + 6.5, FALL + 10), (p["leg"] - 6.5, FALL + 10)], tone["Stand"])
        both([(R + 0.5, FALL + 10), (s, FALL + 10), (s, FALL + 20), (R + 6.5, FALL + 20), (R + 0.5, FALL + 14)], tone["Stand"])
        both([(r - 2.5, FALL), (R, FALL), (R, FALL + 14), (R + 6, FALL + 20), (R + 6, FALL + 24), (R, FALL + 24), (R, p["zt"] - 16), (R + 1.8, p["zt"] - 14), (R + 1.8, p["zt"]), (r, p["zt"]), (r, FALL + LEDGE), (r - 2.5, FALL + LEDGE)], tone["Barrel"])
        Kit.polygon(painter, place, Kit.box(-r, p["zd"], r, p["zd"] + p["dough"] - down), (250, 226, 160))
        Kit.polygon(painter, place, Kit.box(-r, FALL + LEDGE, r, p["zd"]), tone["Die"])
        c = p["cap"]
        both([(R + 2, p["zt"] - 12.5), (c, p["zt"] - 12.5), (c, p["zt"] + NUT), (SHAFT, p["zt"] + NUT), (SHAFT, p["zt"]), (R + 2, p["zt"])], tone["Cap"])
        low = p["zd"] + p["dough"] - down
        Kit.polygon(painter, place, Kit.box(-r, low, r, low + PRESS), tone["Press"])
        side = []
        z = low + PRESS
        while z < p["zh"] - down:
            side.append((SHAFT + DEEP * math.sin(2 * math.pi * z / LEAD), z))
            z += 1.0
        Kit.polygon(painter, place, side + [(-SHAFT + DEEP * math.sin(2 * math.pi * z / LEAD), z) for _x, z in reversed(side)], tone["Screw"])
        Kit.polygon(painter, place, Kit.box(-p["bar"] / 2, p["zh"] - down, p["bar"] / 2, p["zh"] - down + 10), tone["Screw"])
        b = Flow.bowl_size(p)
        xs = sorted({round(x, 1) for x, _y in p["holes"]})
        wide = max(q[0] for q in p["shape"])
        for i, x in enumerate(xs):                   # 落ちていく麺
            path = [(x * (1 - 0.25 * (1 - z / FALL)) + 1.2 * math.sin(z / 9 + i), z) for z in [FALL - (FALL - 12) * k / 16 for k in range(17)]]
            Kit.polygon(painter, place, [(a - wide, z) for a, z in path] + [(a + wide, z) for a, z in reversed(path)], (250, 226, 160), (200, 160, 80))
        Kit.polygon(painter, place, [(-b, 22), (-0.55 * b, 2), (-0.4 * b, 0), (0.4 * b, 0), (0.55 * b, 2), (b, 22)], (222, 90, 80))


class Tool_MakeNoodleMachine:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "noodle_machine.png"), "MenuText": "製麺機作成",
                "ToolTip": "ハンドルを回すと麺が出てくる製麺機を作ります。6種類の口金があり、再生ボタンで麺が出てくる様子を見られます。作った製麺機を選んで押すと、もう一度動かせます"}

    def Activated(self):
        group, v = chosen()
        if group is not None:
            play(group, v)
            return
        dlg = NoodleDialog(FreeCADGui.getMainWindow())
        if not dlg.run():
            return
        v = dlg.values()
        made = Kit.create(t("製麺機作成", "Noodle Maker"), "NoodleMachine", lambda step: build(v, step))
        if not made or v["lay"] != READY:
            return
        group = next((o for o in made[0].InList if o.TypeId == "App::Part"), None)
        if group is not None:
            group.addProperty("App::PropertyString", "NoodleData", "Noodle", "").NoodleData = json.dumps(v)
            play(group, v)


FreeCADGui.addCommand("Ring_MakeNoodleMachine", Tool_MakeNoodleMachine())

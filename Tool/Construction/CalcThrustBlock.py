# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/CalcThrustBlock.py
"""水圧と管の大きさから、スラストブロックの大きさを計算して立体にする"""
import math

import FreeCAD
import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.SheetFile as SheetFile
import Core.ThrustBlock as Block
from Core.MakeKit import t, vec
from Core.QtCompat import QtCore, QtGui, QtWidgets

MPA, BAR = 1000.0, 100.0        # kN/m2 にする倍率
ANGLES = (90.0, 45.0, 22.5, 11.25, 5.625)
DRY = 1000.0                    # 地下水がないときの、水位の深さ
GRAY, BLUE, RED, BROWN = (70, 80, 95), (40, 110, 200), (215, 50, 40), (150, 110, 70)


def pick_point():
    """選んである点。なければ None"""
    for s in FreeCADGui.Selection.getSelectionEx() if FreeCAD.ActiveDocument else []:
        for shape in list(s.SubObjects or ()) or [getattr(s.Object, "Shape", None)]:
            if shape is not None and not shape.isNull() and len(shape.Vertexes) == 1:
                return shape.Vertexes[0].Point
    return None


# ---------------------------------------------------------------- 形
def pipes(v, r):
    """管の立体（mm）。折れ点が原点。戻り値: [立体, ...]"""
    k = 1000.0
    out, arms = [], Block.legs(v)
    size = v["b"], v["h"], v["t"]
    limits = {0: (r["front"], size[2] - r["front"]), 1: (size[0] / 2, size[0] / 2), 2: (r["foot"] - r["middle"], r["middle"] - r["top"])}
    bend = math.radians(Block.turn(v))
    radius = 1.5 * v["d"]
    start = radius * math.tan(bend / 2.0) if bend > 1e-6 else 0.0
    if v["kind"] == "reducer":
        half = (v["d"] - v["d2"]) / 2.0 + 0.02
        out.append(Part.makeCone(v["d"] / 2 * k, v["d2"] / 2 * k, 2 * half * k, vec(-half * k, 0, 0), vec(1, 0, 0)))
        start = half
    for way, d in arms:
        reach = min((limits[i][1 if way[i] > 0 else 0] / abs(way[i]) for i in range(3) if abs(way[i]) > 1e-9))
        # ブロックの角で断面が残らないように、管の太さの分も外へ出す
        end = reach + max(2.0 * d, 0.3)
        out.append(Part.makeCylinder(d / 2 * k, (end - start) * k, vec(*(c * start * k for c in way)), vec(*way)))
    if bend > 1e-6:
        out.append(elbow(v["d"], *(vec(*a[0]) for a in arms)))
    return out


def elbow(d, one, two):
    """曲管の丸い所（mm）。折れ点が原点、one・two = 折れ点から両側へ出る管の向き"""
    k, radius = 1000.0, 1.5 * d
    bend = math.pi - one.getAngle(two)
    start = radius * math.tan(bend / 2.0) * k
    middle = one + two
    middle.normalize()
    center = middle * (radius / math.cos(bend / 2.0) * k)
    axis = one.cross(two)
    axis.normalize()
    p, goal = one * start, two * start
    disc = Part.Face(Part.Wire([Part.makeCircle(d / 2 * k, p, one)]))
    # 折れ点の側を回る向きを選ぶ
    side = min((1.0, -1.0), key=lambda s: (FreeCAD.Rotation(axis, s * math.degrees(bend)).multVec(p - center) + center - goal).Length)
    return disc.revolve(center, axis, side * math.degrees(bend))


def build(v, r, step=None):
    """[(名前, 表示名, 形, 色), ...]。管の折れ点を place に置き、押す力を heading の向きにする"""
    say = step or (lambda *_: None)
    k = 1000.0
    say(15, t("管を作っています...", "Creating the pipe..."))
    parts = pipes(v, r)
    box = Part.makeBox(v["t"] * k, v["b"] * k, v["h"] * k,
                       vec(-r["front"] * k, -v["b"] / 2 * k, (r["middle"] - r["foot"]) * k))
    say(45, t("ブロックから管の分を抜いています...", "Cutting the pipe out of the block..."))
    block = Kit.carve(box, parts)
    say(75, t("管をまとめています...", "Joining the pipe..."))
    pipe = Kit.join(parts[0], parts[1:])
    turned = FreeCAD.Rotation(vec(0, 0, 1), v["heading"] + (180.0 if v["kind"] == "vbend" and Block.thrust(v)[0] < 0 else 0.0))
    place = FreeCAD.Placement(v["place"] or vec(0, 0, 0), turned)
    for shape in (block, pipe):
        shape.Placement = place.multiply(shape.Placement)
    return [("ThrustBlock", t("スラストブロック", "Thrust block"), block, (0.72, 0.72, 0.70)),
            ("ThrustPipe", t("管", "Pipe"), pipe, (0.20, 0.42, 0.72))]


# ---------------------------------------------------------------- 画面
class ThrustDialog(Kit.KitDialog):
    PICTURE = (470, 400)
    SMALL = True                # 枝管・細いほうの管の欄を出すか

    def __init__(self, parent=None):
        super(ThrustDialog, self).__init__(self.heading()[0], parent)
        self.place, self.answer = pick_point(), None
        outer = self.form
        tabs = QtWidgets.QTabWidget()
        outer.addRow(tabs)

        def _page(text):
            page = QtWidgets.QWidget()
            self.form = QtWidgets.QFormLayout(page)
            tabs.addTab(page, text)

        _page(t("① 管と水圧", "1. Pipe and pressure"))
        self.fitting_rows()
        self.combo_type = self.combo(t("管の種類:", "Pipe type:"), [t(p[0], p[1]) for p in Block.PIPES] + [t("外径を数値で入れる", "Enter the outer diameter")])
        self.combo_size = self.combo(t("呼び径:", "Nominal size:"), [])
        self.combo_small = self.combo(t("枝管・細いほうの呼び径:", "Branch / smaller size:"), []) if self.SMALL else QtWidgets.QComboBox()
        self.spin_d = self.spin(t("管の外径:", "Outer diameter:"), 169.0, 20.0, 4000.0, 10.0)
        if self.SMALL:
            self.spin_small = self.spin(t("枝管・細いほうの外径:", "Branch / smaller diameter:"), 118.0, 20.0, 4000.0, 10.0)
        else:
            self.spin_small = QtWidgets.QDoubleSpinBox()        # 画面には出さない
        self.combo_unit = self.combo(t("水圧の単位:", "Pressure unit:"), ["PN（bar）", "MPa", t("水頭 m", "Head (m)")])
        self.spin_pressure = self.spin(t("上流からの水圧:", "Pressure from upstream:"), 10.0, 0.0, 1000.0, 1.0, "", 3)
        self.spin_drop = self.spin(t("水圧を測った所より低い分:", "Depth below the pressure point:"), 0.0, -500.0, 500.0, 1.0, " m", 2)
        self.spin_hammer = self.spin(t("水撃圧（弁を閉めたときなど）:", "Water hammer:"), 0.5, 0.0, 10.0, 0.05, " MPa", 3)
        self.spin_hammer.setToolTip(t("目安: ダクタイル鉄管・鋼管 0.45〜0.55、塩ビ管 0.25 MPa ほど。設計の条件が決まっているときは、その値を入れてください。",
                                      "Rough guide: 0.45 to 0.55 MPa for iron and steel, about 0.25 MPa for PVC. Use the project value if there is one."))
        self.spin_test = self.spin(t("試験の水圧（0なら使わない）:", "Test pressure (0 = not used):"), 0.0, 0.0, 20.0, 0.1, " MPa", 3)
        self.spin_speed = self.spin(t("水の速さ:", "Flow velocity:"), 1.0, 0.0, 10.0, 0.1, " m/s", 2)

        _page(t("② 土", "2. Soil"))
        self.spin_cover = self.spin(t("土被り（地面から管の上まで）:", "Cover (ground to top of pipe):"), 1.2, 0.0, 30.0, 0.1, " m", 2)
        self.check_water = self.check(t("地下水がある", "Groundwater"), False)
        self.spin_water = self.spin(t("地面から地下水までの深さ:", "Depth to groundwater:"), 1.0, 0.0, 30.0, 0.1, " m", 2)
        self.combo_soil = self.combo(t("土の種類（目安の値を入れる）:", "Soil (fills typical values):"), [t(s[0], s[1]) for s in Block.SOILS] + [t("数値で入れる", "Enter values")])
        self.spin_soil = self.spin(t("土の重さ:", "Unit weight:"), 18.0, 5.0, 30.0, 0.5, " kN/m³")
        self.spin_wet = self.spin(t("水の中での土の重さ:", "Submerged unit weight:"), 10.0, 1.0, 20.0, 0.5, " kN/m³")
        self.spin_phi = self.spin(t("内部摩擦角:", "Friction angle:"), 30.0, 0.0, 50.0, 1.0, "°")
        self.spin_friction = self.spin(t("ブロックの底と土の摩擦係数:", "Base friction coefficient:"), 0.5, 0.0, 1.0, 0.05, "", 2)
        self.spin_capacity = self.spin(t("地盤の許容支持力（下向き）:", "Allowable ground pressure:"), 100.0, 5.0, 5000.0, 10.0, " kN/m²", 0)
        self.combo_method = self.combo(t("横の支え方:", "Lateral resistance:"), [
            t("背面の土（受働土圧）＋ 底の摩擦", "Passive earth pressure + base friction"), t("底の摩擦だけ（背面を掘り返すおそれがある所）", "Base friction only"),
            t("背面の許容支圧だけ（海外で多い方法）", "Allowable lateral bearing only")])
        self.spin_bearing = self.spin(t("背面の許容支圧:", "Allowable lateral bearing:"), 100.0, 5.0, 2000.0, 10.0, " kN/m²", 0)

        _page(t("③ ブロック", "3. Block"))
        self.combo_auto = self.combo(t("大きさ:", "Size:"), self.sizing())
        self.spin_b = self.spin(t("幅（押される面の横幅）:", "Width (across the thrust):"), 1.0, 0.05, 30.0, 0.05, " m", 3)
        self.spin_h = self.spin(t("高さ:", "Height:"), 1.0, 0.05, 30.0, 0.05, " m", 3)
        self.spin_t = self.spin(t("奥行き（押される向きの長さ）:", "Depth (along the thrust):"), 1.0, 0.05, 30.0, 0.05, " m", 3)
        self.spin_wrap = self.spin(t("管のまわりのコンクリートの厚さ（最小）:", "Minimum concrete around the pipe:"), 0.2, 0.05, 2.0, 0.05, " m", 2)
        self.spin_roof = self.spin(t("ブロックの上の土の厚さ（最小）:", "Minimum soil above the block:"), 0.3, 0.0, 5.0, 0.1, " m", 2)
        self.spin_concrete = self.spin(t("コンクリートの重さ:", "Concrete unit weight:"), 23.0, 15.0, 30.0, 0.5, " kN/m³")
        self.spin_safe = self.spin(t("安全率（滑り）:", "Safety factor (sliding):"), 1.5, 1.0, 5.0, 0.1, "", 2)
        self.spin_safe_up = self.spin(t("安全率（浮き上がり）:", "Safety factor (uplift):"), 1.2, 1.0, 5.0, 0.1, "", 2)
        self.spin_heading = self.spin(self.heading()[1], 0.0, -360.0, 360.0, 15.0, "°")
        self.form = outer
        self.button(t("計算書をExcelに書き出す", "Export the calculation to Excel"), self.export)

        self.combo_type.currentIndexChanged.connect(self.fill_sizes)
        self.combo_size.currentIndexChanged.connect(self.take_sizes)
        self.combo_small.currentIndexChanged.connect(self.take_sizes)
        self.combo_soil.currentIndexChanged.connect(self.take_soil)
        self.combo_unit.currentIndexChanged.connect(self.change_unit)
        self.unit = 0
        self.fill_sizes()
        self.start()

    # ---- 縦の曲がり用の画面と違う所
    def heading(self):
        """(画面の題, 向きの欄の見出し)"""
        return t("スラストブロックの計算", "Thrust Block Design"), t("立体の向き（押される向き。0で右）:", "Direction of thrust (0 = right):")

    def sizing(self):
        return [t("自動（条件を満たす一番小さい形）", "Automatic (smallest that passes)"), t("自分で入れて確かめる", "Enter and check")]

    def fitting_rows(self):
        self.combo_kind = self.combo(t("場所:", "Fitting:"), [
            t("水平の曲管", "Horizontal bend"), t("T字管（分岐）", "Tee"), t("管の行き止まり（栓）", "Dead end (cap)"),
            t("片落管（太さが変わる所）", "Reducer"), t("仕切弁（閉めたとき）", "Closed valve"), t("上下の曲管（1か所）", "Vertical bend (single)")])
        self.combo_angle = self.combo(t("曲がる角度:", "Bend angle:"), ["90°", "45°", "22.5° (22 1/2°)", "11.25° (11 1/4°)", "5.625° (5 5/8°)", t("数値で入れる", "Enter a value")], 1)
        self.spin_angle = self.spin(t("角度:", "Angle:"), 45.0, 1.0, 120.0, 1.0, "°", 3)
        self.spin_slope1 = self.spin(t("上流側の管の傾き（上りが＋）:", "Upstream slope (+ is up):"), 0.0, -80.0, 80.0, 5.0, "°", 3)
        self.spin_slope2 = self.spin(t("下流側の管の傾き（上りが＋）:", "Downstream slope (+ is up):"), -22.5, -80.0, 80.0, 5.0, "°", 3)

    def fitting(self):
        """曲がりの種類と角度"""
        i = self.combo_angle.currentIndex()
        return {"kind": Block.KINDS[self.combo_kind.currentIndex()], "angle": ANGLES[i] if i < 5 else self.spin_angle.value(),
                "slope1": self.spin_slope1.value(), "slope2": self.spin_slope2.value()}

    # ---- 種類を選ぶと値が入る所
    def table(self):
        i = self.combo_type.currentIndex()
        return Block.PIPES[i][2] if i < len(Block.PIPES) else {}

    def fill_sizes(self, *_args):
        """管の種類に合わせて、呼び径の一覧を入れ替える。同じ呼び径があれば残す"""
        sizes = list(self.table())
        for box, first in ((self.combo_size, 150), (self.combo_small, 100)):
            before = str(box.currentText()) or str(first)
            box.blockSignals(True)
            box.clear()
            box.addItems([str(s) for s in sizes])
            if sizes:
                old = float(before) if before.replace(".", "").isdigit() else first
                box.setCurrentIndex(min(range(len(sizes)), key=lambda i: abs(sizes[i] - old)))
            box.blockSignals(False)
        self.take_sizes()

    def take_sizes(self, *_args):
        table = self.table()
        sizes = list(table)
        if sizes:
            self.spin_d.setValue(table[sizes[max(self.combo_size.currentIndex(), 0)]])
            self.spin_small.setValue(table[sizes[max(self.combo_small.currentIndex(), 0)]])
        self.refresh()

    def take_soil(self, *_args):
        i = self.combo_soil.currentIndex()
        if i < len(Block.SOILS):
            for box, value in zip((self.spin_soil, self.spin_wet, self.spin_phi, self.spin_friction), Block.SOILS[i][2:]):
                box.setValue(value)
        self.refresh()

    def change_unit(self, *_args):
        """単位を変えたら、同じ水圧になるように数字も直す"""
        rates = (BAR, MPA, Block.WATER)
        now = self.combo_unit.currentIndex()
        value = self.spin_pressure.value() * rates[self.unit] / rates[now]
        self.unit = now
        self.spin_pressure.setValue(value)
        self.refresh()

    def values(self):
        rest = self.spin_pressure.value() * (BAR, MPA, Block.WATER)[self.unit] + self.spin_drop.value() * Block.WATER
        design = max(rest + self.spin_hammer.value() * MPA, self.spin_test.value() * MPA)
        return {
            **self.fitting(), "d": self.spin_d.value() / 1000.0, "d2": self.spin_small.value() / 1000.0,
            "rest": rest, "pressure": design,
            "tested": self.spin_test.value() * MPA > rest + self.spin_hammer.value() * MPA, "speed": self.spin_speed.value(),
            "cover": self.spin_cover.value(), "water": self.spin_water.value() if self.check_water.isChecked() else DRY,
            "soil": self.spin_soil.value(), "wet": min(self.spin_wet.value(), self.spin_soil.value()), "phi": self.spin_phi.value(),
            "friction": self.spin_friction.value(), "capacity": self.spin_capacity.value(),
            "method": "bearing" if self.combo_method.currentIndex() == 2 else "passive", "passive": 1.0 if self.combo_method.currentIndex() == 0 else 0.0,
            "bearing": self.spin_bearing.value(), "auto": self.combo_auto.currentIndex() == 0, "b": self.spin_b.value(), "h": self.spin_h.value(),
            "t": self.spin_t.value(), "wrap": self.spin_wrap.value(), "roof": self.spin_roof.value(), "concrete": self.spin_concrete.value(),
            "safe": self.spin_safe.value(), "safe_up": self.spin_safe_up.value(), "heading": self.spin_heading.value(), "place": self.place}

    def _enable(self, v):
        """使わない欄を薄くする"""
        table, small = bool(self.table()), v["kind"] in ("tee", "reducer")
        for box, on in ((self.combo_size, table), (self.combo_small, table and small), (self.spin_d, not table), (self.spin_small, not table and small),
                        (self.combo_angle, v["kind"] == "hbend"), (self.spin_angle, v["kind"] == "hbend" and self.combo_angle.currentIndex() == 5),
                        (self.spin_slope1, v["kind"] == "vbend"), (self.spin_slope2, v["kind"] == "vbend"),
                        (self.spin_speed, v["kind"] in ("hbend", "vbend")), (self.spin_water, self.check_water.isChecked()),
                        (self.spin_bearing, v["method"] == "bearing"), (self.spin_friction, v["method"] != "bearing"),
                        (self.spin_phi, v["passive"] > 0 and v["method"] != "bearing"), (self.spin_safe_up, v["kind"] == "vbend")):
            box.setEnabled(on)
        for box in (self.spin_b, self.spin_h, self.spin_t):
            box.setEnabled(not v["auto"])

    # ---- 計算
    def status(self):
        v = self.values()
        self._enable(v)
        self.answer = None
        push, lift = Block.thrust(v)
        lines = [t(f"設計の水圧: {v['pressure'] / MPA:.3f} MPa", f"Design pressure: {v['pressure'] / MPA:.3f} MPa")
                 + (t("（試験の水圧）", " (test pressure)") if v["tested"] else t("（水圧＋水撃圧）", " (static + water hammer)"))]
        if v["pressure"] <= 0:
            return lines, [t("水圧が 0 以下です。", "The pressure is zero or negative.")], False
        if v["kind"] == "reducer" and v["d2"] >= v["d"] - 1e-6:
            return lines, [t("細いほうの管を、太いほうより小さくしてください。", "The smaller pipe must be smaller than the main pipe.")], False
        if v["kind"] == "tee" and v["d2"] > v["d"] + 1e-6:
            return lines, [t("枝管を、本管の太さ以下にしてください。", "The branch must not be larger than the main pipe.")], False
        if v["kind"] == "vbend" and not 0.5 <= abs(v["slope1"] - v["slope2"]) <= 120:
            return lines, [t("上流側と下流側の傾きを、0.5°〜120° の差が出るように入れてください。", "The two slopes must differ by 0.5 to 120 degrees.")], False
        text = t(f"<b>押す力: 横へ {abs(push):.1f} kN</b>（約 {abs(push) / 9.80665:.1f} トン）", f"<b>Thrust: {abs(push):.1f} kN sideways</b> (about {abs(push) / 9.80665:.1f} tf)")
        if abs(lift) > 0.005:
            text += t(f"、<b>{'上' if lift > 0 else '下'}へ {abs(lift):.1f} kN</b>", f", <b>{abs(lift):.1f} kN {'up' if lift > 0 else 'down'}</b>")
        lines.append(text)
        if v["auto"]:
            size = Block.smallest(v)
            if size is None:
                return lines, [self.failure([v])], False
            v["b"], v["h"], v["t"] = size
            for box, value in zip((self.spin_b, self.spin_h, self.spin_t), size):
                box.blockSignals(True)
                box.setValue(value)
                box.blockSignals(False)
        r = {k: float(x) for k, x in Block.check(v, v["b"], v["h"], v["t"]).items()}
        self.answer = v, r

        def _mark(good):
            return "<span style='color:#1b7a3d;'><b>OK</b></span>" if good else "<span style='color:#c62828;'><b>NG</b></span>"

        lines.append(t(f"<b>ブロック: 幅 {v['b']:.2f} × 高さ {v['h']:.2f} × 奥行き {v['t']:.2f} m</b>（コンクリート {r['concrete']:.2f} m³）",
                       f"<b>Block: width {v['b']:.2f} x height {v['h']:.2f} x depth {v['t']:.2f} m</b> (concrete {r['concrete']:.2f} m³)"))
        if abs(push) > 0.005:
            lines.append(_mark(r["slide"] >= v["safe"] - 1e-9) + t(f" 滑り: 支える力 {r['resist']:.1f} kN、安全率 {r['slide']:.2f}（{v['safe']:g} 以上）",
                                                                 f" Sliding: resistance {r['resist']:.1f} kN, factor {r['slide']:.2f} (min {v['safe']:g})"))
        if lift > 0.005:
            lines.append(_mark(r["hold"] >= v["safe_up"] - 1e-9) + t(f" 浮き上がり: 重さ {r['weight']:.1f} kN、安全率 {r['hold']:.2f}（{v['safe_up']:g} 以上）",
                                                                   f" Uplift: weight {r['weight']:.1f} kN, factor {r['hold']:.2f} (min {v['safe_up']:g})"))
        lines.append(_mark(r["ground"] <= v["capacity"] + 1e-9) + t(f" 沈下: 地盤への圧力 {r['ground']:.1f} kN/m²（{v['capacity']:g} 以下）",
                                                                  f" Settlement: ground pressure {r['ground']:.1f} kN/m² (max {v['capacity']:g})"))
        return lines, self.notes(v, r), self.fits(v)

    @staticmethod
    def failure(every, where=""):
        """大きさが見つからないときの説明"""
        deep = max(v["soil"] * max(v["cover"] - v["wrap"], 0.0) for v in every)
        if deep >= min(v["capacity"] for v in every) * 0.75:
            return t(f"{where}条件を満たす大きさが見つかりませんでした。深いので、上の土の重さだけで {deep:.0f} kN/m² あり、地盤の許容支持力に近いか、超えています。"
                     "許容支持力は深い所ほど大きく取れることが多いので、その深さでの値を確かめてください。",
                     f"{where}No size passes. The soil above alone weighs {deep:.0f} kN/m², close to or above the allowable ground pressure. "
                     "The allowable value is often higher at depth, so check the value for this depth.")
        return t(f"{where}条件を満たす大きさが見つかりませんでした。地盤の支持力や土の値を確かめるか、離脱防止継手などの別の方法を考えてください。",
                 f"{where}No size passes. Check the soil values, or consider restrained joints instead.")

    @staticmethod
    def fits(v):
        """管がブロックに入るか"""
        big = max(v["d"], v["d2"]) if v["kind"] == "tee" else v["d"]
        slim = {**v, "wrap": 0.02}
        return min(v["b"], v["h"]) > big + 0.02 and v["t"] >= Block.least(slim)[2] - 1e-9

    def notes(self, v, r):
        out = []
        if not self.fits(v):
            out.append(t("ブロックが管より小さすぎます。", "The block is too small for the pipe."))
        elif any(a < b - 1e-6 for a, b in zip((v["b"], v["h"], v["t"]), Block.least(v))):
            out.append(t(f"管のまわりのコンクリートが {v['wrap']:g} m より薄い所があります。", f"The concrete around the pipe is thinner than {v['wrap']:g} m in places."))
        if not v["auto"] and not bool(Block.spread(v, v["b"], v["h"], r["tail"])):
            out.append(t("幅か高さに比べて、奥行きが浅いです。鉄筋がないと、端まで力が届かないことがあります。",
                         "The block is shallow for its width or height. Without rebar the force may not reach the edges."))
        if v["cover"] < 0.6:
            out.append(t("土被りが浅い所です。凍結や、車の重さも確かめてください。", "The cover is shallow. Also check frost and traffic loads."))
        if v["phi"] < 15 and v["passive"] and v["method"] != "bearing":
            out.append(t("やわらかい土です。ブロックより、離脱防止継手のほうが向いていることがあります。", "Soft soil: restrained joints may be a better choice than a block."))
        if v["passive"] and v["method"] != "bearing" or v["method"] == "bearing":
            out.append(t("背面は、掘り返していない地山か、よく締め固めた土に当ててください。", "The back must bear on undisturbed or well-compacted soil."))
        return out

    # ---- 絵
    def paint(self, painter, width, height):
        if self.answer is None:
            return
        v, r = self.answer
        b, h, deep, x0 = v["b"], v["h"], v["t"], r["front"]
        out = max(v["d"] * 1.5, 0.25)
        reach = max(deep, 0.1)
        flip = -1.0 if v["kind"] == "vbend" and Block.thrust(v)[0] < 0 else 1.0

        def _pen(color, wide=1.0, dash=False):
            pen = QtGui.QPen(QtGui.QColor(*color))
            pen.setWidthF(wide)
            if dash:
                pen.setStyle(QtCore.Qt.DashLine)
            painter.setPen(pen)

        def _text(x, y, wide, text, flag=QtCore.Qt.AlignLeft):
            painter.drawText(QtCore.QRectF(x, y, wide, 17), flag, text)

        def _view(left, wide, axis, low, high):
            """1つの向きの絵。axis = 縦に取る向き（1 = 横、2 = 上）"""
            k = min((wide - 70) / (reach + 2 * out), (height - 110) / max(high - low, 1e-6))
            cx, cy = left + wide / 2.0, 60 + (height - 110) / 2.0

            def _p(x, y=None):
                x, y = x if y is None else (x, y)       # (x, y) の組でも、2つの数でもよい
                return QtCore.QPointF(cx + (x + x0 - deep / 2.0) * k, cy - (y - (low + high) / 2.0) * k)

            return _p, k

        def _pipe(place, axis):
            for way, d in Block.legs(v):
                x, y = way[0], way[axis]
                size = math.hypot(x, y)
                if size < 1e-6:
                    continue
                far = max(deep, b if axis == 1 else h) / 2.0 + out
                nx, ny = -y / size * d / 2.0, x / size * d / 2.0
                x, y = x / size * far, y / size * far
                Kit.polygon(painter, place, [(nx, ny), (x + nx, y + ny), (x - nx, y - ny), (-nx, -ny)], (150, 190, 235), BLUE)

        def _arrow(place, x, y, dx, dy, k):
            """赤い矢印。長さは画面で 34"""
            size = math.hypot(dx, dy)
            ux, uy, long = dx / size, dy / size, 34.0 / k
            a, e = place(x, y), place(x + ux * long, y + uy * long)
            _pen(RED, 3.0)
            painter.drawLine(a, e)
            for s in (1.0, -1.0):
                painter.drawLine(e, place(x + ux * long * 0.7 - uy * s * long * 0.22, y + uy * long * 0.7 + ux * s * long * 0.22))

        half = width / 2.0
        # 上から見た図
        place, k = _view(0, half, 1, -b / 2 - out, b / 2 + out)
        Kit.polygon(painter, place, [(-x0, -b / 2), (deep - x0, -b / 2), (deep - x0, b / 2), (-x0, b / 2)], (222, 222, 216), GRAY)
        _pipe(place, 1)
        if r["push"] > 0.005:
            _arrow(place, 0, 0, 1, 0, k)
        _pen(GRAY)
        _text(8, 6, half, t("上から見た図", "Plan"))
        _text(8, 24, half, t(f"幅 {b:.2f} m × 奥行き {deep:.2f} m", f"Width {b:.2f} m x depth {deep:.2f} m"))
        # 横から見た図（地面を 0 とせず、管の中心を 0 とする）
        ground, water = r["middle"], r["middle"] - v["water"]
        low, high = min(-(r["foot"] - r["middle"]), -v["d"]) - out * 0.3, ground + out * 0.2
        place, k = _view(half, half, 2, low, high)
        side = deep / 2.0 + out
        middle = deep / 2.0 - x0
        Kit.polygon(painter, place, [(middle - side, low), (middle + side, low), (middle + side, ground), (middle - side, ground)], (246, 238, 226), None)
        base = -(r["foot"] - r["middle"])
        Kit.polygon(painter, place, [(-x0, base), (deep - x0, base), (deep - x0, base + h), (-x0, base + h)], (222, 222, 216), GRAY)
        _pipe(place, 2)
        _pen(BROWN, 2.0)
        painter.drawLine(place(middle - side, ground), place(middle + side, ground))
        if water > low:
            _pen(BLUE, 1.4, True)
            painter.drawLine(place(middle - side, water), place(middle + side, water))
        lift = r["lift"]
        if math.hypot(r["push"], lift) > 0.005:
            _arrow(place, 0, 0, r["push"], lift, k)
        _pen(GRAY)
        _text(half + 8, 6, half, t("横から見た図", "Side"))
        _text(half + 8, 24, half, t(f"高さ {h:.2f} m・土被り {v['cover']:.2f} m", f"Height {h:.2f} m, cover {v['cover']:.2f} m"))
        _pen(RED)
        _text(8, height - 24, width - 16, t("赤い矢印: 水が管を押す向き", "Red arrow: direction of thrust")
              + ("" if flip > 0 else t("（下流から上流へ）", " (toward upstream)")))

    # ---- 計算書
    def export(self):
        self.refresh()
        if self.answer is None:
            QtWidgets.QMessageBox.warning(self, str(self.windowTitle()), t("先に、計算できる値を入れてください。", "Enter valid values first."))
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, t("計算書をExcelに書き出す", "Export the Calculation"),
                                                        t("スラストブロック計算書.xlsx", "thrust_block.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            SheetFile.save(path, self.sheets())
        except OSError as e:
            FreeCAD.Console.PrintError(f"CalcThrustBlock: {e}\n")
            QtWidgets.QMessageBox.warning(self, str(self.windowTitle()), t(
                "保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてからもう一度押してください。",
                "The file could not be saved. If it is open in Excel, close it and try again."))
            return
        QtWidgets.QMessageBox.information(self, str(self.windowTitle()), t(f"書き出しました。\n{path}", f"Saved.\n{path}"))

    def sheets(self):
        return [self.sheet(*self.answer)]

    def sheet(self, v, r, name=""):
        rows = [[(t("スラストブロック計算書", "Thrust Block Calculation") + (f"（{name}）" if name else ""), "title")],
                [(t("工事名:", "Project:"), "bold"), None, (t("場所:", "Location:"), "bold"), None], []]

        def _part(title):
            rows.append([(title, "bold")])
            rows.append([(x, "head") for x in (t("項目", "Item"), t("値", "Value"), t("単位", "Unit"), t("式・説明", "Formula / note"))])

        def _row(name, value, unit="", text="", strong=False):
            style = ("strong" if strong else "metre") if isinstance(value, float) else "center"
            rows.append([(name, "cell"), (round(value, 4) if isinstance(value, float) else value, style), (unit, "center"), (text, "cell")])

        kind = v["kind"]
        _part(t("1. 条件", "1. Conditions"))
        _row(t("場所", "Fitting"), t("上下の曲管", "Vertical bend") if kind == "vbend" else str(self.combo_kind.currentText()))
        _row(t("管の種類", "Pipe type"), str(self.combo_type.currentText()) + (f" φ{self.combo_size.currentText()}" if self.table() else ""))
        _row(t("管の外径 D", "Outer diameter D"), v["d"], "m")
        if kind in ("tee", "reducer"):
            _row(t("枝管・細いほうの外径 d", "Branch / smaller diameter d"), v["d2"], "m")
        if kind == "hbend":
            _row(t("曲がる角度 θ", "Bend angle"), v["angle"], "°")
        if kind == "vbend":
            _row(t("上流側の傾き α1", "Upstream slope a1"), v["slope1"], "°", t("上りが＋", "+ is up"))
            _row(t("下流側の傾き α2", "Downstream slope a2"), v["slope2"], "°", t("上りが＋", "+ is up"))
        _row(t("静かなときの水圧", "Static pressure"), v["rest"] / MPA, "MPa", t("上流からの水圧 ＋ 低い分の水頭", "Upstream pressure + head difference"))
        _row(t("水撃圧", "Water hammer"), self.spin_hammer.value(), "MPa")
        _row(t("設計の水圧 p", "Design pressure p"), v["pressure"] / MPA, "MPa", t("試験の水圧のほうが大きいので、それを使う", "Test pressure governs") if v["tested"] else t("水圧 ＋ 水撃圧", "Static + water hammer"), True)
        _row(t("土被り", "Soil cover"), v["cover"], "m")
        _row(t("地下水の深さ", "Groundwater depth"), v["water"] if v["water"] < DRY else t("なし", "None"), "m" if v["water"] < DRY else "")
        _row(t("土の単位体積重量 γ / 水中 γ'", "Soil unit weight / submerged"), f"{v['soil']:g} / {v['wet']:g}", "kN/m³")
        _row(t("内部摩擦角 φ", "Friction angle"), v["phi"], "°")
        _row(t("底の摩擦係数 μ", "Base friction"), v["friction"])
        _row(t("地盤の許容支持力", "Allowable ground pressure"), v["capacity"], "kN/m²")
        rows.append([])
        _part(t("2. 水が管を押す力（スラスト力）", "2. Thrust"))
        text = {"hbend": "P = 2 (p + ρV²) A sin(θ/2)", "tee": "P = p a", "cap": "P = p A", "valve": "P = p A", "reducer": "P = p (A - a)",
                "vbend": "Ph = (p + ρV²) A (cos α1 - cos α2),  Pv = (p + ρV²) A (sin α1 - sin α2)"}[kind]
        _row(t("管の断面積 A（外径で計算）", "Pipe area A (outer diameter)"), Block.area(v["d"]), "m²", "π D² / 4")
        if kind in ("tee", "reducer"):
            _row(t("細いほうの断面積 a", "Smaller area a"), Block.area(v["d2"]), "m²", "π d² / 4")
        _row(t("横へ押す力 P", "Horizontal thrust P"), r["push"], "kN", text, True)
        if kind == "vbend":
            _row(t("上へ押す力 Pv（下向きは −）", "Upward thrust Pv (down is -)"), r["lift"], "kN", "", True)
        rows.append([])
        _part(t("3. ブロックの大きさ", "3. Block"))
        for name, value, unit in ((t("幅 B", "Width B"), v["b"], "m"), (t("高さ H", "Height H"), v["h"], "m"), (t("奥行き T", "Depth T"), v["t"], "m"),
                                  (t("地面からブロックの上まで H1", "Ground to top H1"), r["top"], "m"), (t("地面からブロックの底まで H2", "Ground to bottom H2"), r["foot"], "m"),
                                  (t("コンクリートの量", "Concrete"), r["concrete"], "m³")):
            _row(name, value, unit)
        around = 2 * (v["b"] + v["t"]) * v["h"]
        _row(t("型枠の面積（まわり4面）", "Formwork (four sides)"), around, "m²", t(f"管の穴は引いていません。背面を地山に直接打つなら {around - v['b'] * v['h']:.2f} m²",
                                                                       f"Pipe openings not deducted. {around - v['b'] * v['h']:.2f} m² if the back is cast against soil"))
        rows.append([])
        _part(t("4. 重さ", "4. Weights"))
        _row(t("上の土 W1", "Soil above W1"), r["w1"], "kN", t("地下水より下は、水中の重さで計算", "Submerged weight below groundwater"))
        _row(t("中の水 W2", "Water inside W2"), r["w2"], "kN", t("管そのものの重さは入れていません（安全側）", "Pipe weight ignored (safe side)"))
        _row(t("コンクリート W3", "Concrete W3"), r["w3"], "kN", f"{v['concrete']:g} kN/m³")
        _row(t("浮力 U", "Buoyancy U"), r["float"], "kN")
        _row(t("底にかかる重さ W", "Net weight W"), r["weight"], "kN", "W = W1 + W2 + W3 - U", True)
        rows.append([])
        _part(t("5. 滑り", "5. Sliding"))
        if v["method"] == "bearing":
            _row(t("背面の面積", "Back area"), r["face"], "m²", t("管が抜ける分を引く", "Less the pipe opening"))
            _row(t("背面で支える力 R", "Back resistance R"), r["back"], "kN", t(f"許容支圧 {v['bearing']:g} kN/m² × 面積", f"Allowable {v['bearing']:g} kN/m² x area"), True)
        else:
            _row(t("底の摩擦 R1", "Base friction R1"), r["rub"], "kN", t("μ × W（上へ押す力は引く）", "Friction x W, less the upward thrust") if r["lift"] > 0 else "μ W")
            _row(t("受働土圧の係数 Kp", "Passive coefficient Kp"), r["kp"], "", "tan²(45° + φ/2)")
            _row(t("背面の受働土圧 R2", "Passive resistance R2"), r["back"], "kN",
                 (t("Kp × 幅 × 土の圧力の合計（H1〜H2）", "Kp x width x soil pressure from H1 to H2") + (t("、管が抜ける分を引く", ", less the pipe opening") if r["hole"] else ""))
                 if v["passive"] else t("見込まない", "Not counted"))
            _row(t("支える力 R", "Resistance R"), r["resist"], "kN", "R = R1 + R2", True)
        if r["push"] > 0.005:
            _row(t("安全率 R / P", "Factor R / P"), r["slide"], "", t(f"{v['safe']:g} 以上", f"{v['safe']:g} or more"), True)
            _row(t("判定", "Result"), "OK" if r["slide"] >= v["safe"] - 1e-9 else "NG")
        rows.append([])
        _part(t("6. 浮き上がりと沈下", "6. Uplift and settlement"))
        if r["lift"] > 0.005:
            _row(t("浮き上がりの安全率 W / Pv", "Uplift factor W / Pv"), r["hold"], "", t(f"{v['safe_up']:g} 以上", f"{v['safe_up']:g} or more"), True)
            _row(t("判定", "Result"), "OK" if r["hold"] >= v["safe_up"] - 1e-9 else "NG")
        _row(t("地盤への圧力", "Ground pressure"), r["ground"], "kN/m²", t(f"{v['capacity']:g} 以下（地下水がないとして計算）", f"{v['capacity']:g} or less (groundwater ignored)"), True)
        _row(t("判定", "Result"), "OK" if r["ground"] <= v["capacity"] + 1e-9 else "NG")
        rows.append([])
        for x in (t("式は、土地改良事業計画設計基準「パイプライン」9.8 スラスト力の検討の考え方によります。", "Based on section 9.8 (thrust) of the Japanese pipeline design standard for land improvement."),
                  t("地震・液状化、車の重さ、ブロックの傾き、コンクリートの強さは計算していません。発注者の基準と土質試験の値で確かめてください。",
                    "Earthquake, liquefaction, traffic load, tilting and concrete strength are not checked. Verify with the client's standard and soil tests.")):
            rows.append([(x, "note")])
        return SheetFile.Sheet(name or t("計算書", "Calculation"), [38, 30, 11, 66], rows, 0, False, ["A1:D1"])


# ---------------------------------------------------------------- コマンド
class Tool_CalcThrustBlock:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "thrust_block.png"), "MenuText": "スラストブロックの計算（上水の配管）",
                "ToolTip": "水圧・管の太さ・曲がる角度・土被りから、水が管を押す力を計算し、支えるコンクリートの大きさを決めて立体にします"}

    def Activated(self):
        dlg = ThrustDialog(FreeCADGui.getMainWindow())
        if not dlg.run() or dlg.answer is None:
            return
        v, r = dlg.answer
        Kit.create(t("スラストブロックの計算", "Thrust Block Design"), "ThrustBlock", lambda step: build(v, r, step))


FreeCADGui.addCommand("Construction_CalcThrustBlock", Tool_CalcThrustBlock())

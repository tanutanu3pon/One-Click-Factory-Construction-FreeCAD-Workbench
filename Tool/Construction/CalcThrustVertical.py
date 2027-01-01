# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/CalcThrustVertical.py
"""縦に曲がる配管（段差・伏せ越し・上越し）の、曲がりごとのスラストブロックを計算して立体にする"""
import math

import FreeCAD
import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.SheetFile as SheetFile
import Core.ThrustBlock as Block
from Core.MakeKit import t, vec
from Core.QtCompat import QtCore, QtGui
from Tool.Construction.CalcThrustBlock import ANGLES, BLUE, BROWN, DRY, GRAY, MPA, RED, ThrustDialog, elbow

SINGLE, DOWN, UP, UNDER, OVER = range(5)
NUMBERS = "①②③④"


def route(v):
    """配管の折れ点。[(x, z, 上流側の傾き, 下流側の傾き), ...]。最初の折れ点が原点（m）"""
    if v["shape"] == SINGLE:
        return [(0.0, 0.0, v["slope1"], v["slope2"])]
    a, h = v["angle"], v["step"]
    run = 0.0 if a > 89.999 else h / math.tan(math.radians(a))
    way = -1.0 if v["shape"] in (DOWN, UNDER) else 1.0
    out = [(0.0, 0.0, 0.0, way * a), (run, way * h, way * a, 0.0)]
    if v["shape"] in (UNDER, OVER):
        out += [(run + v["span"], way * h, 0.0, -way * a), (2 * run + v["span"], 0.0, -way * a, 0.0)]
    return out


def bends(v):
    """曲がりごとの計算の条件。深い所ほど土被りと水圧が大きい"""
    out = []
    for x, z, one, two in route(v):
        out.append({**v, "kind": "vbend", "slope1": one, "slope2": two, "x": x, "z": z, "cover": v["cover"] - z,
                    "rest": v["rest"] - z * Block.WATER, "pressure": v["pressure"] - z * Block.WATER})
    return out


def tangent(v, bend):
    """曲管の丸みが、折れ点から管に沿って占める長さ"""
    return 1.5 * v["d"] * math.tan(math.radians(abs(bend["slope2"] - bend["slope1"])) / 2.0)


def crest(bend):
    """山（水が管を上へ押す曲がり）か"""
    return Block.thrust(bend)[1] > 0


# ---------------------------------------------------------------- 形
def build(v, found, step=None):
    """found = [(曲がりの条件, 計算の結果), ...]。[(名前, 表示名, 形, 色), ...] を返す"""
    say = step or (lambda *_: None)
    k, d = 1000.0, v["d"]
    say(10, t("管を作っています...", "Creating the pipe..."))
    spots = [vec(b["x"] * k, 0, b["z"] * k) for b, _r in found]
    ways = []
    for b, _r in found:
        one, two = math.radians(b["slope1"]), math.radians(b["slope2"])
        ways.append((vec(-math.cos(one), 0, -math.sin(one)), vec(math.cos(two), 0, math.sin(two))))
    starts = [tangent(v, b) * k for b, _r in found]
    parts = []                                  # 上流から順に: 直管, 曲管, 直管, 曲管, ... 直管

    def _straight(p, way, length):
        parts.append(Part.makeCylinder(d / 2 * k, length, p, way))

    def _end(b):
        return (b["t"] + b["h"] + max(2.0 * d, 0.3)) * k

    _straight(spots[0] + ways[0][0] * starts[0], ways[0][0], _end(found[0][0]))
    for i, spot in enumerate(spots):
        curve = elbow(d, *ways[i])
        curve.translate(spot)
        parts.append(curve)
        p = spot + ways[i][1] * starts[i]
        if i + 1 < len(spots):
            _straight(p, ways[i][1], (spots[i + 1] - spot).Length - starts[i] - starts[i + 1])
        else:
            _straight(p, ways[i][1], _end(found[i][0]))
    out = []
    for i, (b, r) in enumerate(found):
        say(25 + 50 * i // len(found), t(f"ブロック {i + 1} / {len(found)} を作っています...", f"Block {i + 1} / {len(found)}..."))
        box = Part.makeBox(b["t"] * k, b["b"] * k, b["h"] * k,
                           vec((b["x"] - b["t"] / 2) * k, -b["b"] / 2 * k, (b["z"] + r["middle"] - r["foot"]) * k))
        near = [p for p in parts if box.BoundBox.intersect(p.BoundBox)]
        kind = t("山", "crest") if crest(b) else t("谷", "sag")
        out.append(("ThrustBlock", t(f"スラストブロック{i + 1}（{kind}）", f"Thrust block {i + 1} ({kind})"), Kit.carve(box, near), (0.72, 0.72, 0.70)))
    say(85, t("管をまとめています...", "Joining the pipe..."))
    out.append(("ThrustPipe", t("管", "Pipe"), Kit.join(parts[0], parts[1:]), (0.20, 0.42, 0.72)))
    place = FreeCAD.Placement(v["place"] or vec(0, 0, 0), FreeCAD.Rotation(vec(0, 0, 1), v["heading"]))
    for _name, _label, shape, _color in out:
        shape.Placement = place.multiply(shape.Placement)
    return out


# ---------------------------------------------------------------- 画面
class VerticalDialog(ThrustDialog):
    PICTURE = (600, 380)
    SMALL = False

    def heading(self):
        return (t("スラストブロックの計算（縦の曲がり・伏せ越し）", "Thrust Block Design (Vertical Bends)"),
                t("立体の向き（水の流れる向き。0で右）:", "Flow direction (0 = right):"))

    def sizing(self):
        return [t("自動（曲がりごとに一番小さい形）", "Automatic (smallest for each bend)"), t("自動（全部同じ大きさにそろえる）", "Automatic (same size for all)"),
                t("自分で入れて確かめる（全部同じ）", "Enter and check (same for all)")]

    def fitting_rows(self):
        self.combo_shape = self.combo(t("配管の形:", "Layout:"), [
            t("坂の変わり目（1か所）", "Grade change (one bend)"), t("段差を下りる（2か所）", "Step down (two bends)"), t("段差を上る（2か所）", "Step up (two bends)"),
            t("伏せ越し（下をくぐる・4か所）", "Under-crossing (four bends)"), t("上越し（上を越える・4か所）", "Over-crossing (four bends)")], UNDER)
        self.combo_angle = self.combo(t("曲管の角度:", "Bend angle:"), ["90°", "45°", "22.5° (22 1/2°)", "11.25° (11 1/4°)", "5.625° (5 5/8°)", t("数値で入れる", "Enter a value")], 1)
        self.spin_angle = self.spin(t("角度:", "Angle:"), 45.0, 1.0, 90.0, 1.0, "°", 3)
        self.spin_step = self.spin(t("段差の高さ（管の中心から中心）:", "Height difference (center to center):"), 1.5, 0.05, 50.0, 0.1, " m", 3)
        self.spin_span = self.spin(t("くぐる・越える所の長さ（折れ点の間）:", "Length of the crossing (between bends):"), 4.0, 0.05, 500.0, 0.5, " m", 3)
        self.spin_slope1 = self.spin(t("上流側の管の傾き（上りが＋）:", "Upstream slope (+ is up):"), 0.0, -90.0, 90.0, 5.0, "°", 3)
        self.spin_slope2 = self.spin(t("下流側の管の傾き（上りが＋）:", "Downstream slope (+ is up):"), -22.5, -90.0, 90.0, 5.0, "°", 3)

    def fitting(self):
        i = self.combo_angle.currentIndex()
        return {"kind": "vbend", "shape": self.combo_shape.currentIndex(), "angle": ANGLES[i] if i < 5 else self.spin_angle.value(),
                "step": self.spin_step.value(), "span": self.spin_span.value(), "slope1": self.spin_slope1.value(), "slope2": self.spin_slope2.value()}

    def values(self):
        v = super(VerticalDialog, self).values()
        v["d2"] = v["d"]
        v["size"] = self.combo_auto.currentIndex()
        v["auto"] = v["size"] < 2
        return v

    def _enable(self, v):
        table, single = bool(self.table()), v["shape"] == SINGLE
        for box, on in ((self.combo_size, table), (self.spin_d, not table), (self.combo_angle, not single),
                        (self.spin_angle, not single and self.combo_angle.currentIndex() == 5), (self.spin_step, not single),
                        (self.spin_span, v["shape"] in (UNDER, OVER)), (self.spin_slope1, single), (self.spin_slope2, single),
                        (self.spin_water, self.check_water.isChecked()), (self.spin_bearing, v["method"] == "bearing"),
                        (self.spin_friction, v["method"] != "bearing"), (self.spin_phi, v["passive"] > 0 and v["method"] != "bearing")):
            box.setEnabled(on)
        for box in (self.spin_b, self.spin_h, self.spin_t):
            box.setEnabled(not v["auto"])

    # ---- 計算
    def status(self):
        v = self.values()
        self._enable(v)
        self.answer = None
        lines = [t(f"設計の水圧: {v['pressure'] / MPA:.3f} MPa", f"Design pressure: {v['pressure'] / MPA:.3f} MPa")
                 + (t("（試験の水圧）", " (test pressure)") if v["tested"] else t("（水圧＋水撃圧）", " (static + water hammer)"))
                 + t("。深い所は、水の重さの分だけ高くなります", ". Lower bends get the extra head")]
        every = bends(v)
        if min(b["pressure"] for b in every) <= 0:
            return lines, [t("水圧が 0 以下の所があります。", "The pressure is zero or negative somewhere.")], False
        if not all(0.5 <= abs(b["slope2"] - b["slope1"]) <= 120 for b in every):
            return lines, [t("上流側と下流側の傾きを、0.5°〜120° の差が出るように入れてください。", "The two slopes must differ by 0.5 to 120 degrees.")], False
        if min(b["cover"] for b in every) < 0:
            return lines, [t("管が地面から出ます。土被りを深くするか、段差を小さくしてください。", "The pipe comes out of the ground. Use more cover or a smaller step.")], False
        for a, b in zip(every, every[1:]):
            size = math.dist((a["x"], a["z"]), (b["x"], b["z"]))
            if size < tangent(v, a) + tangent(v, b) + 0.01:
                return lines, [t(f"曲がりの間（{size:.2f} m）が短く、曲管が入りません。段差か長さを大きくしてください。",
                                 f"The bends are only {size:.2f} m apart, too close to fit. Increase the step or the length.")], False
        if v["size"] == 0:
            sizes = [Block.smallest(b) for b in every]
        elif v["size"] == 1:
            sizes = [Block.smallest(every[0], every[1:])] * len(every)
        else:
            sizes = [(v["b"], v["h"], v["t"])] * len(every)
        lost = [i for i, size in enumerate(sizes) if size is None]
        if lost:
            return lines, [self.failure([every[i] for i in lost], t(f"{'・'.join(NUMBERS[i] for i in lost)}: ", f"Bend {', '.join(str(i + 1) for i in lost)}: "))], False
        if v["auto"]:                           # 手で入れる欄にも、一番大きい物を入れておく
            for box, value in zip((self.spin_b, self.spin_h, self.spin_t), (max(x) for x in zip(*sizes))):
                box.blockSignals(True)
                box.setValue(value)
                box.blockSignals(False)
        found = []
        for b, size in zip(every, sizes):
            b["b"], b["h"], b["t"] = size
            found.append((b, {k: float(x) for k, x in Block.check(b, *size).items()}))
        self.answer = v, found
        for i, (b, r) in enumerate(found):
            fine = bool(Block.good(b, r))
            mark = "<span style='color:#1b7a3d;'><b>OK</b></span>" if fine else "<span style='color:#c62828;'><b>NG</b></span>"
            up = r["lift"] > 0
            lines.append(t(
                f"{mark} <b>{NUMBERS[i]} {'山' if up else '谷'}</b>: {'上' if up else '下'}へ {abs(r['lift']):.1f} kN・横へ {r['push']:.1f} kN → "
                f"<b>幅 {b['b']:.2f} × 高さ {b['h']:.2f} × 奥行き {b['t']:.2f} m</b>",
                f"{mark} <b>{NUMBERS[i]} {'crest' if up else 'sag'}</b>: {abs(r['lift']):.1f} kN {'up' if up else 'down'}, {r['push']:.1f} kN sideways: "
                f"<b>{b['b']:.2f} x {b['h']:.2f} x {b['t']:.2f} m</b> (W x H x D)"))
            lines.append("　　" + "　".join(self.factors(b, r)))
        total = sum(r["concrete"] for _b, r in found)
        lines.append(t(f"コンクリートの合計: <b>{total:.2f} m³</b>", f"Total concrete: <b>{total:.2f} m³</b>"))
        return lines, self.remarks(v, found), all(self.fits(b) for b, _r in found)

    @staticmethod
    def factors(b, r):
        """安全率を短く並べる"""
        out = []
        if r["push"] > 0.005:
            out.append((r["slide"] >= b["safe"] - 1e-9, t(f"滑り {r['slide']:.2f}（{b['safe']:g} 以上）", f"sliding {r['slide']:.2f} (min {b['safe']:g})")))
        if r["lift"] > 0.005:
            out.append((r["hold"] >= b["safe_up"] - 1e-9, t(f"浮き上がり {r['hold']:.2f}（{b['safe_up']:g} 以上）", f"uplift {r['hold']:.2f} (min {b['safe_up']:g})")))
        out.append((r["ground"] <= b["capacity"] + 1e-9, t(f"地盤 {r['ground']:.0f} kN/m²（{b['capacity']:g} 以下）", f"ground {r['ground']:.0f} kN/m² (max {b['capacity']:g})")))
        return [x if fine else f"<span style='color:#c62828;'>{x}</span>" for fine, x in out]

    def remarks(self, v, found):
        out = []
        if not all(self.fits(b) for b, _r in found):
            out.append(t("ブロックが管より小さすぎます。", "The block is too small for the pipe."))
        for i, ((a, p), (b, q)) in enumerate(zip(found, found[1:])):
            wide = (a["t"] + b["t"]) / 2 - abs(b["x"] - a["x"])
            tall = min(p["foot"], q["foot"]) - max(p["top"], q["top"])
            if wide > 1e-6 and tall > 1e-6:
                out.append(t(f"{NUMBERS[i]}と{NUMBERS[i + 1]}のブロックが重なります。1つのブロックにまとめて打つか、間をあけてください。",
                             f"Blocks {i + 1} and {i + 2} overlap. Cast them as one block or move the bends apart."))
            elif wide > 1e-6:
                out.append(t(f"{NUMBERS[i]}と{NUMBERS[i + 1]}のブロックが上下に並びます。上のブロックの重さも、下のブロックにかかります。",
                             f"Blocks {i + 1} and {i + 2} are above each other. The lower one also carries the upper one."))
        if any(crest(b) for b, _r in found):
            out.append(t("山のブロックは重さで押さえます。上の土を取り除くと、浮き上がるおそれがあります。", "Crest blocks work by weight. Removing the soil above may let them lift."))
        if any(not crest(b) for b, _r in found):
            out.append(t("谷のブロックは、下の地盤で支えます。底をよく締め固めてください。", "Sag blocks bear on the ground below. Compact the base well."))
        if min(b["cover"] for b, _r in found) < 0.6:
            out.append(t("土被りが浅い所があります。凍結や、車の重さも確かめてください。", "The cover is shallow in places. Also check frost and traffic loads."))
        return out

    # ---- 絵
    def paint(self, painter, width, height):
        if self.answer is None:
            return
        v, found = self.answer
        out = max(2.0 * v["d"], 0.6)
        xs = [b["x"] + s * (b["t"] / 2 + out) for b, _r in found for s in (-1, 1)]
        ground = v["cover"] + v["d"] / 2.0
        low = min(b["z"] + r["middle"] - r["foot"] for b, r in found) - 0.25
        left, right, high = min(xs), max(xs), ground + 0.1
        k = min((width - 24) / (right - left), (height - 66) / (high - low))
        cx, cy = width / 2.0, 30 + (height - 60) / 2.0

        def _p(x, z=None):
            x, z = x if z is None else (x, z)
            return QtCore.QPointF(cx + (x - (left + right) / 2) * k, cy - (z - (low + high) / 2) * k)

        def _pen(color, wide=1.0, dash=False):
            pen = QtGui.QPen(QtGui.QColor(*color))
            pen.setWidthF(wide)
            if dash:
                pen.setStyle(QtCore.Qt.DashLine)
            painter.setPen(pen)

        def _text(x, y, wide, text, flag=QtCore.Qt.AlignLeft):
            painter.drawText(QtCore.QRectF(x, y, wide, 17), flag, text)

        Kit.polygon(painter, _p, [(left, low), (right, low), (right, ground), (left, ground)], (246, 238, 226), None)
        for b, r in found:
            foot = b["z"] + r["middle"] - r["foot"]
            x0, x1 = b["x"] - b["t"] / 2, b["x"] + b["t"] / 2
            Kit.polygon(painter, _p, [(x0, foot), (x1, foot), (x1, foot + b["h"]), (x0, foot + b["h"])], (214, 214, 208), GRAY)
        first, last = found[0][0], found[-1][0]
        line = [(b["x"], b["z"]) for b, _r in found]

        def _far(b, slope, way):
            a = math.radians(slope)
            size = min((b["x"] - left) / max(math.cos(a), 1e-6) if way < 0 else (right - b["x"]) / max(math.cos(a), 1e-6), b["t"] + b["h"] + out)
            if way * math.sin(a) < -1e-6:       # 絵の下へはみ出さないように
                size = min(size, max(b["z"] - low - v["d"] / 2, 0.0) / abs(math.sin(a)))
            return b["x"] + way * math.cos(a) * size, b["z"] + way * math.sin(a) * size

        line = [_far(first, first["slope1"], -1)] + line + [_far(last, last["slope2"], 1)]
        for (x, z), (u, w) in zip(line, line[1:]):
            size = math.hypot(u - x, w - z) or 1.0
            nx, nz = -(w - z) / size * v["d"] / 2, (u - x) / size * v["d"] / 2
            Kit.polygon(painter, _p, [(x + nx, z + nz), (u + nx, w + nz), (u - nx, w - nz), (x - nx, z - nz)], (150, 190, 235), BLUE)
        _pen(BROWN, 2.0)
        painter.drawLine(_p(left, ground), _p(right, ground))
        if v["water"] < DRY and ground - v["water"] > low:
            _pen(BLUE, 1.4, True)
            painter.drawLine(_p(left, ground - v["water"]), _p(right, ground - v["water"]))
        for i, (b, r) in enumerate(found):
            push, lift = Block.thrust(b)
            size = math.hypot(push, lift)
            ux, uz, long = push / size, lift / size, 40.0 / k
            x, z = b["x"], b["z"]
            tip = x + ux * long, z + uz * long
            _pen(RED, 3.0)
            painter.drawLine(_p(x, z), _p(*tip))
            for s in (1.0, -1.0):
                painter.drawLine(_p(*tip), _p(x + ux * long * 0.72 - uz * s * long * 0.2, z + uz * long * 0.72 + ux * s * long * 0.2))
            _pen((20, 30, 45))
            spot = _p(x - b["t"] / 2, z + r["middle"] - r["top"])
            _text(spot.x() + 3, spot.y() + 1, 30, NUMBERS[i])
        _pen(GRAY)
        _text(8, 6, width - 16, t("横から見た図（水は左から右へ流れます）", "Side view (water flows left to right)"))
        _pen(RED)
        _text(8, height - 22, width - 16, t("赤い矢印: 水が管を押す向き", "Red arrow: direction of thrust"))

    # ---- 計算書
    def sheets(self):
        v, found = self.answer
        rows = [[(t("スラストブロック計算書（縦の曲がり）", "Thrust Block Calculation (Vertical Bends)"), "title")],
                [(t("工事名:", "Project:"), "bold"), None, None, None, (t("場所:", "Location:"), "bold")],
                [(t(f"配管の形: {self.combo_shape.currentText()}　管の外径: {v['d'] * 1000:g} mm", f"Layout: {self.combo_shape.currentText()}, outer diameter {v['d'] * 1000:g} mm"), "text")], []]
        rows.append([(x, "head") for x in (
            t("曲がり", "Bend"), t("位置 m", "Position (m)"), t("土被り m", "Cover (m)"), t("設計の水圧 MPa", "Pressure (MPa)"), t("横へ kN", "Sideways (kN)"),
            t("上へ kN（下は −）", "Upward (kN, down is -)"), t("幅 m", "Width (m)"), t("高さ m", "Height (m)"), t("奥行き m", "Depth (m)"),
            t("コンクリート m³", "Concrete (m³)"), t("型枠 m²", "Formwork (m²)"), t("滑り", "Sliding"), t("浮き上がり", "Uplift"), t("地盤 kN/m²", "Ground (kN/m²)"), t("判定", "Result"))])
        for i, (b, r) in enumerate(found):
            rows.append([(f"{NUMBERS[i]} {t('山', 'crest') if crest(b) else t('谷', 'sag')}", "cell"), (round(b["x"], 3), "metre"), (round(b["cover"], 3), "metre"),
                         (round(b["pressure"] / MPA, 4), "metre"), (round(r["push"], 2), "metre"), (round(r["lift"], 2), "metre"),
                         (b["b"], "strong"), (b["h"], "strong"), (b["t"], "strong"), (round(r["concrete"], 3), "metre"),
                         (round(2 * (b["b"] + b["t"]) * b["h"], 3), "metre"),
                         (round(r["slide"], 2) if r["push"] > 0.005 else "-", "center"), (round(r["hold"], 2) if r["lift"] > 0.005 else "-", "center"),
                         (round(r["ground"], 1), "center"), ("OK" if bool(Block.good(b, r)) else "NG", "center")])
        rows.append([(t("合計", "Total"), "label")] + [("", "cell")] * 8 + [(round(sum(r["concrete"] for _b, r in found), 3), "strong"),
                    (round(sum(2 * (b["b"] + b["t"]) * b["h"] for b, _r in found), 3), "strong")] + [("", "cell")] * 4)
        rows += [[]] + [[(x, "note")] for x in [t(f"安全率: 滑り {v['safe']:g} 以上、浮き上がり {v['safe_up']:g} 以上、地盤への圧力 {v['capacity']:g} kN/m² 以下。くわしい計算は、次のシートから。",
                                                  f"Required: sliding {v['safe']:g}, uplift {v['safe_up']:g}, ground pressure up to {v['capacity']:g} kN/m². Details follow on the next sheets.")]
                         + self.remarks(v, found)]
        out = [SheetFile.Sheet(t("まとめ", "Summary"), [12] + [14] * 14, rows, 0, True)]
        for i, (b, r) in enumerate(found):
            out.append(self.sheet(b, r, t(f"曲がり{i + 1}", f"Bend {i + 1}")))
        return out


# ---------------------------------------------------------------- コマンド
class Tool_CalcThrustVertical:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "thrust_vertical.png"), "MenuText": "スラストブロックの計算（縦の曲がり・伏せ越し）",
                "ToolTip": "段差や伏せ越しなど、縦に曲がる配管のスラストブロックを、曲がりごとに計算して立体にします"}

    def Activated(self):
        dlg = VerticalDialog(FreeCADGui.getMainWindow())
        if not dlg.run() or dlg.answer is None:
            return
        v, found = dlg.answer
        Kit.create(t("スラストブロックの計算（縦の曲がり・伏せ越し）", "Thrust Block Design (Vertical Bends)"), "ThrustVertical",
                   lambda step: build(v, found, step))


FreeCADGui.addCommand("Construction_CalcThrustVertical", Tool_CalcThrustVertical())

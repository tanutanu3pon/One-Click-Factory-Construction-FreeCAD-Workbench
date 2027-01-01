# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/CalcSandCone.py
"""砂置換法（JIS A 1214）: 現場の土の密度と、締固め度を計算する"""
import os

import FreeCADGui

import Core.SoilTest as Soil
from Core.DataSheet import BAD, GOOD, DataDialog, Item, show, t
from Core.QtCompat import QtWidgets


class SandDialog(DataDialog):
    ITEMS = (
        Item("h1", "掘り出した土", "Excavated soil", kind="head"),
        Item("soil", "ぬれたままの土＋容器の質量", "Wet soil + container", "g"),
        Item("can", "容器の質量（なければ空）", "Container (empty if none)", "g"),
        Item("h2", "孔に入れた砂", "Sand poured into the hole", kind="head"),
        Item("before", "砂を入れる前の測定器＋砂の質量", "Apparatus + sand before", "g"),
        Item("after", "砂を入れた後の測定器＋残った砂の質量", "Apparatus + sand after", "g"),
        Item("h3", "土の水分（2つはかると平均します）", "Water content (average of two)", kind="head"),
        Item("a1", "皿1＋ぬれた土の質量", "Dish 1 + wet soil", "g"),
        Item("b1", "皿1＋乾いた土の質量", "Dish 1 + dry soil", "g"),
        Item("c1", "皿1の質量", "Dish 1", "g"),
        Item("a2", "皿2＋ぬれた土の質量", "Dish 2 + wet soil", "g"),
        Item("b2", "皿2＋乾いた土の質量", "Dish 2 + dry soil", "g"),
        Item("c2", "皿2の質量", "Dish 2", "g"),
        Item("w0", "含水比が分かっているとき（皿の代わり）", "Known water content (instead of dishes)", "%"),
        Item("h4", "計算した値", "Results", kind="head"),
        Item("used", "孔に入った砂の質量", "Sand in the hole", "g", 0, "out"),
        Item("volume", "試験孔の体積", "Volume of the hole", "cm³", 0, "out"),
        Item("w", "含水比 w", "Water content w", "%", 1, "out"),
        Item("wet_density", "湿潤密度 ρt", "Wet density", "g/cm³", 3, "out"),
        Item("dry_density", "乾燥密度 ρd", "Dry density", "g/cm³", 3, "out"),
        Item("degree", "締固め度", "Degree of compaction", "%", 1, "out"),
        Item("air", "空気間隙率 va", "Air voids", "%", 1, "out"),
        Item("wetness", "飽和度 Sr", "Saturation", "%", 1, "out"),
        Item("mark", "判定（1つずつ）", "Result (each)", "", 0, "out"),
    )
    STRONG = ("dry_density", "degree", "mark")

    def __init__(self, parent=None):
        super(SandDialog, self).__init__(t("砂置換法による土の密度試験", "Sand Replacement Density Test"), t(
            "掘った孔に砂を入れて体積をはかり、土の密度と締固め度を計算します（JIS A 1214）。はかった質量を、孔ごとに縦に打ってください。",
            "Measures the volume of a dug hole with sand and calculates the density and the degree of compaction (JIS A 1214). "
            "Enter the measured masses, one column per hole."), [f"No.{i}" for i in (1, 2, 3)], parent)
        self.grid(t("① はかった値", "1. Measurements"), True)
        self.page(t("② 砂と基準の値", "2. Sand and standard"))
        self.spin_density = self.spin("試験用砂の密度", "Density of the test sand", 0.0, 0.0, 3.0, 0.01, "g/cm³", 3)
        self.spin_funnel = self.spin("漏斗とベースプレートを満たす砂の質量", "Sand filling the funnel and base plate", 0.0, 0.0, 20000.0, 10.0, "g", 1)
        self.spin_most = self.spin("最大乾燥密度", "Maximum dry density", 0.0, 0.0, 3.5, 0.01, "g/cm³", 3)
        self.spin_grain = self.spin("土粒子の密度（空気間隙率と飽和度を出すとき）", "Particle density (for air voids and saturation)", 0.0, 0.0, 5.0, 0.01, "g/cm³", 3)
        self.combo_size = self.combo("土の最大粒径", "Maximum particle size", [(f"{d:g} mm", f"{d:g} mm") for d, _v in Soil.HOLES], 2)
        self.combo_work = self.combo("工種", "Work type", [(s[0], s[1]) for s in Soil.STANDARDS] + [("数値で入れる", "Enter a value")], 0)
        self.spin_low = self.spin("締固め度の下限（数値で入れるとき）", "Required compaction (when entered)", 90.0, 50.0, 110.0, 1.0, "%", 1)
        self.note(t("砂の密度と漏斗の砂の質量は、使う砂と測定器で変わります。較正した値を入れるか、③で計算してください。",
                    "The sand density and the funnel mass depend on your sand and apparatus. Enter calibrated values or use tab 3."))

        self.page(t("③ 砂の較正（任意）", "3. Calibration (optional)"))
        self.spin_m1 = self.spin("測定器だけの質量 m1", "Apparatus only m1", 0.0, 0.0, 50000.0, 10.0, "g", 1)
        self.spin_m2 = self.spin("水を満たした測定器の質量 m2", "Apparatus filled with water m2", 0.0, 0.0, 50000.0, 10.0, "g", 1)
        self.spin_heat = self.spin("水の温度", "Water temperature", 20.0, 0.0, 40.0, 1.0, "℃", 1)
        self.sands = [self.spin(f"砂を満たした測定器の質量 {i}回目", f"Apparatus filled with sand, no. {i}", 0.0, 0.0, 50000.0, 10.0, "g", 1) for i in (1, 2, 3)]
        self.pours = [(self.spin(f"漏斗に入れる前の質量 {i}回目", f"Before filling the funnel, no. {i}", 0.0, 0.0, 50000.0, 10.0, "g", 1),
                       self.spin(f"漏斗に入れた後の質量 {i}回目", f"After filling the funnel, no. {i}", 0.0, 0.0, 50000.0, 10.0, "g", 1)) for i in (1, 2, 3)]
        self.lbl_check = self.words()
        self.btn_use = self.button(self.line(), t("この結果を②に入れる", "Use these results in tab 2"), self.use)
        self.found = (None, None)
        self.refresh()

    def words(self):
        box = QtWidgets.QLabel()
        self.form.addRow(box)
        return box

    def line(self):
        row = QtWidgets.QHBoxLayout()
        self.form.addRow(row)
        return row

    def file_names(self):
        return t("砂置換法_用紙.xlsx", "sand_cone_form.xlsx"), t("砂置換法_計算書.xlsx", "sand_cone_report.xlsx")

    # ---- 較正
    def calibrate(self):
        """[説明, ...]。求めた (砂の密度, 漏斗の砂) は found に入れる"""
        lines, density, funnel = [], None, None
        m1, m2 = self.spin_m1.value(), self.spin_m2.value()

        def _text(name, answer, digits, unit):
            fine = answer[1] <= Soil.SPREAD + 1e-9
            return (f"{name}: <b>{Soil.near(answer[0], digits):.{digits}f} {unit}</b>　" + t(f"ばらつき {answer[1]:.2f}%", f"spread {answer[1]:.2f}%")
                    + (f" <span style='color:{GOOD};'>OK</span>" if fine else
                       f" <span style='color:{BAD};'>{t('0.85% を超えています。はかり直してください', 'above 0.85%. Repeat the test')}</span>"))

        if m1 > 0 and m2 > m1:
            volume = (m2 - m1) / Soil.water_density(self.spin_heat.value())
            lines.append(t(f"測定器の体積: {volume:,.1f} cm³", f"Volume of the apparatus: {volume:,.1f} cm³"))
            answer = Soil.average([(s.value() - m1) / volume for s in self.sands if s.value() > m1])
            if answer:
                density = Soil.near(answer[0], 3)
                lines.append(_text(t("砂の密度", "Sand density"), answer, 3, "g/cm³"))
        answer = Soil.average([a.value() - b.value() for a, b in self.pours if a.value() > b.value() > 0])
        if answer:
            funnel = Soil.near(answer[0], 0)
            lines.append(_text(t("漏斗を満たす砂", "Sand in the funnel"), answer, 0, "g"))
        self.found = density, funnel
        return lines or [t("質量を入れると、ここに結果が出ます（3回ずつはかります）。", "Enter the masses to see the results (three trials each).")]

    def use(self, *_args):
        for value, box in zip(self.found, (self.spin_density, self.spin_funnel)):
            if value:
                box.setValue(value)
        self.refresh()

    # ---- 計算
    def work(self, values):
        self.lbl_check.setText("<br>".join(self.calibrate()))
        self.btn_use.setEnabled(any(self.found))
        i = self.combo_work.currentIndex()
        typed = i >= len(Soil.STANDARDS)
        self.spin_low.setEnabled(typed)
        low, means = (self.spin_low.value(), {}) if typed else Soil.STANDARDS[i][2:]
        density, funnel, most = self.spin_density.value(), self.spin_funnel.value(), self.spin_most.value()
        found, notes = [], []
        started = [any(v is not None for v in column.values()) for column in values]
        ready = density > 0 and funnel > 0
        if any(started) and not ready:
            notes.append(t("②で、試験用砂の密度と、漏斗を満たす砂の質量を入れてください。", "Enter the sand density and the funnel mass in tab 2."))
        need = Soil.HOLES[self.combo_size.currentIndex()][1]
        for name, column, begun in zip(self.names, values, started):
            out = {}
            found.append(out)
            if not begun:
                continue
            pair = [Soil.near(m, 1) for m in (Soil.moisture(column[f"a{k}"], column[f"b{k}"], column[f"c{k}"]) for k in (1, 2)) if m is not None]
            w = Soil.near(sum(pair) / len(pair), 1) if pair else column["w0"]
            if w is not None:
                out["w"] = w
            elif column["a1"] is not None and column["b1"] is not None:
                notes.append(t(f"{name}: 皿の質量の大小がおかしいです。", f"{name}: check the dish masses."))
            if not ready or None in (column["soil"], column["before"], column["after"]) or w is None:
                continue
            hole = {"soil": column["soil"] - (column["can"] or 0.0), "before": column["before"], "after": column["after"], "w": w}
            answer = Soil.sand(hole, density, funnel, most, self.spin_grain.value())
            if answer is None:
                notes.append(t(f"{name}: 砂か土の質量が合いません。前と後を取り違えていないか確かめてください。", f"{name}: the masses do not fit. Check before and after."))
                continue
            out.update(answer)
            if out["volume"] < need * 0.95:
                notes.append(t(f"{name}: 孔が小さめです（{out['volume']:,.0f} cm³）。最大粒径 {self.combo_size.currentText()} の目安は {need:,.0f} cm³ 以上です。",
                               f"{name}: the hole is small ({out['volume']:,.0f} cm³). At least {need:,.0f} cm³ is recommended for {self.combo_size.currentText()}."))
            if out.get("air") is not None and out["air"] < 0:
                notes.append(t(f"{name}: 空気間隙率が − です。土粒子の密度か、含水比を確かめてください。", f"{name}: negative air voids. Check the particle density or the water content."))
            if out.get("degree", 0.0) > 105.0:
                notes.append(t(f"{name}: 締固め度が 105% を超えています。最大乾燥密度と、砂の値を確かめてください。", f"{name}: compaction above 105%. Check the maximum dry density and the sand values."))
        lines = []
        degrees = [c["degree"] for c in found if "degree" in c]
        if degrees:
            each, middle, need_mean, fine = Soil.judge(degrees, low, means)
            marks = iter(each)
            for column in found:
                if "degree" in column:
                    column["mark"] = "OK" if next(marks) else "NG"
            color, word = (GOOD, t("合格", "Pass")) if fine else (BAD, t("不合格", "Fail"))
            lines.append(t(f"締固め度の平均: <b>{middle:.1f}%</b>（{len(degrees)} 孔）　最小: {min(degrees):.1f}%　<span style='color:{color};'><b>{word}</b></span>",
                           f"Average compaction: <b>{middle:.1f}%</b> ({len(degrees)} holes), lowest {min(degrees):.1f}%. <span style='color:{color};'><b>{word}</b></span>"))
            rule = t(f"基準: 1つずつ {low:g}% 以上", f"Required: each {low:g}% or more")
            if need_mean is not None:
                rule += t(f"、平均（X{min(len(degrees), 10)}）{need_mean:g}% 以上", f", average (X{min(len(degrees), 10)}) {need_mean:g}% or more")
            lines.append(rule)
            if means and need_mean is None:
                notes.append(t("平均の基準は、3・6・10孔のときに決まっています。今は1つずつの値だけで判定しています。",
                               "Average limits are defined for 3, 6 or 10 holes. Only the individual values are judged now."))
            if not fine and means and len(degrees) == 3 and all(each):
                notes.append(t("3孔の平均が足りません。もう3孔はかって、6孔の平均で見る方法があります。", "The 3-hole average is too low. Three more holes can be added and judged as X6."))
        elif any("dry_density" in c for c in found):
            notes.append(t("②で最大乾燥密度を入れると、締固め度を計算します。", "Enter the maximum dry density in tab 2 to get the degree of compaction."))
        if not any(started):
            lines.append(t("はかった質量を表に入れてください。「見本を入れる」で、使い方を試せます。", "Enter the measured masses. \"Fill in a sample\" shows how it works."))
        return found, lines, notes

    def idle(self, box):
        if box is self.spin_low:
            return self.combo_work.currentIndex() < len(Soil.STANDARDS)
        if box is self.spin_heat:
            return self.spin_m2.value() <= 0
        return super(SandDialog, self).idle(box)

    def extra_rows(self):
        return [[(x, "note")] for x in (
            t("孔の体積 = 孔に入った砂 ÷ 砂の密度、湿潤密度 = 土の質量 ÷ 孔の体積、乾燥密度 = 乾いた土の質量 ÷ 孔の体積、締固め度 = 乾燥密度 ÷ 最大乾燥密度 × 100",
              "Volume = sand in the hole / sand density. Wet density = soil mass / volume. Dry density = dry soil mass / volume. Compaction = dry density / maximum dry density x 100"),
            t("計算と数字の丸め方は JIS A 1214 によります。規格値は工事の仕様書で確かめてください。", "Calculated and rounded according to JIS A 1214. Check the required values in the project specification."))]

    def sample(self, *_args):
        for box, value in ((self.spin_density, 1.350), (self.spin_funnel, 1430.0), (self.spin_most, 2.100), (self.spin_grain, 2.680)):
            box.setValue(value)
        self.combo_work.setCurrentIndex(0)
        self.fill({"soil": ["6177", "6380", "6093"], "can": ["300", "300", "300"], "before": ["8200", "8150", "8180"], "after": ["3088", "2920", "3121"],
                   "a1": ["612.5", "598.3", "605.8"], "b1": ["585.1", "571.0", "578.9"], "c1": ["58.2", "55.6", "57.4"],
                   "a2": ["603.7", "610.9", "597.2"], "b2": ["576.8", "582.9", "570.4"], "c2": ["56.9", "57.7", "55.3"]})


class Tool_CalcSandCone:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "sand_cone.png").replace("\\", "/"),
            "MenuText": "砂置換法の計算（土の密度・締固め度）",
            "ToolTip": "道路の工事などで行う砂置換法の試験の値から、土の密度と締固め度を計算し、合格かどうかを調べます。用紙と計算書もExcelで作れます",
        }

    def Activated(self):
        show(SandDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_CalcSandCone", Tool_CalcSandCone())

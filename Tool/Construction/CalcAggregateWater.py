# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/CalcAggregateWater.py
"""フライパン法: 骨材を乾かして、含水率と表面水率を求める。コンクリートの現場配合にも直す"""
import os

import FreeCADGui

import Core.SoilTest as Soil
from Core.DataSheet import BAD, GOOD, DataDialog, Item, show, t

LIMIT = 0.3             # 2回の試験の、平均との差の限度（%）


class WaterDialog(DataDialog):
    ITEMS = (
        Item("h1", "はかった値", "Measurements", kind="head"),
        Item("a", "皿（フライパン）＋ぬれた骨材の質量", "Pan + wet aggregate", "g"),
        Item("b", "皿（フライパン）＋乾いた骨材の質量", "Pan + dry aggregate", "g"),
        Item("c", "皿（フライパン）の質量", "Pan", "g"),
        Item("h2", "計算した値", "Results", kind="head"),
        Item("wet", "乾かす前の骨材の質量", "Aggregate before drying", "g", 1, "out"),
        Item("dry", "乾かした後の骨材の質量", "Aggregate after drying", "g", 1, "out"),
        Item("water", "含水率 Z", "Total moisture Z", "%", 2, "out"),
        Item("skin", "表面水率 H", "Surface moisture H", "%", 1, "out"),
        Item("mark", "平均との差（0.3% 以内）", "Difference from the mean (within 0.3%)", "", 0, "out"),
    )
    STRONG = ("water", "skin", "mark")

    def __init__(self, parent=None):
        names = [t(f"{a} {i}回目", f"{b} no. {i}") for a, b in (("細骨材", "Fine"), ("粗骨材", "Coarse")) for i in (1, 2)]
        super(WaterDialog, self).__init__(t("骨材の水分（フライパン法）", "Aggregate Moisture (Pan Drying)"), t(
            "骨材を火にかけて乾かし、前と後の質量から水分を計算します。同じときに取った試料で、2回ずつはかります。片方の骨材だけでも計算できます。",
            "Dry the aggregate in a pan and calculate the moisture from the masses before and after. Test two samples taken at the same time. "
            "One type of aggregate alone is fine."), names, parent)
        self.mixed = None
        self.grid(t("① はかった値", "1. Measurements"))
        self.page(t("② 骨材の値", "2. Aggregate"))
        self.spin_soak_s = self.spin("細骨材の吸水率 Q", "Absorption of fine aggregate Q", 0.0, 0.0, 30.0, 0.1, "%", 2)
        self.spin_soak_g = self.spin("粗骨材の吸水率 Q", "Absorption of coarse aggregate Q", 0.0, 0.0, 30.0, 0.1, "%", 2)
        self.combo_size = self.combo("粗骨材の最大寸法", "Maximum size of coarse aggregate", [(f"{d} mm", f"{d} mm") for d in (20, 25, 40, 80)], 0)
        self.note(t("吸水率は、骨材の試験成績表の値を入れてください。0 のままだと、表面水率は含水率と同じになります。",
                    "Use the absorption from the aggregate test report. If it is 0, the surface moisture equals the total moisture."))
        self.page(t("③ 現場配合に直す（任意）", "3. Batch correction (optional)"))
        self.spin_w = self.spin("示方配合の水 W", "Mix design: water W", 0.0, 0.0, 1000.0, 1.0, "kg/m³", 1)
        self.spin_c = self.spin("示方配合のセメント C", "Mix design: cement C", 0.0, 0.0, 2000.0, 1.0, "kg/m³", 1)
        self.spin_s = self.spin("示方配合の細骨材 S", "Mix design: fine aggregate S", 0.0, 0.0, 3000.0, 1.0, "kg/m³", 1)
        self.spin_g = self.spin("示方配合の粗骨材 G", "Mix design: coarse aggregate G", 0.0, 0.0, 3000.0, 1.0, "kg/m³", 1)
        self.spin_big = self.spin("細骨材に混じる 5 mm より大きい粒", "Particles over 5 mm in the fine aggregate", 0.0, 0.0, 40.0, 1.0, "%", 1)
        self.spin_little = self.spin("粗骨材に混じる 5 mm より小さい粒", "Particles under 5 mm in the coarse aggregate", 0.0, 0.0, 40.0, 1.0, "%", 1)
        self.spin_batch = self.spin("1回に練る量", "Batch volume", 1.0, 0.001, 100.0, 0.1, "m³", 3)
        self.refresh()

    def file_names(self):
        return t("骨材の水分_用紙.xlsx", "aggregate_moisture_form.xlsx"), t("骨材の水分_計算書.xlsx", "aggregate_moisture_report.xlsx")

    def work(self, values):
        found, lines, notes = [], [], []
        self.mixed = None
        soaks = (self.spin_soak_s.value(), self.spin_soak_g.value())
        size = (20, 25, 40, 80)[self.combo_size.currentIndex()]
        least = (400.0, size * 100.0)
        for i, (name, column) in enumerate(zip(self.names, values)):
            out = {}
            found.append(out)
            if column["a"] is None or column["b"] is None:
                continue
            water = Soil.moisture(column["a"], column["b"], column["c"])
            if water is None:
                notes.append(t(f"{name}: 質量の大小がおかしいです。ぬれた骨材と乾いた骨材を取り違えていないか確かめてください。",
                               f"{name}: check the masses. The wet and dry values may be swapped."))
                continue
            dish = column["c"] or 0.0
            out.update(wet=column["a"] - dish, dry=column["b"] - dish, water=Soil.near(water, 2))
            out["skin"] = Soil.near(Soil.surface(out["water"], soaks[i // 2]), 1)
            if out["wet"] < least[i // 2] - 1e-6:
                notes.append(t(f"{name}: 試料が少なめです。{least[i // 2]:,.0f} g 以上で試験します。", f"{name}: the sample is small. Use at least {least[i // 2]:,.0f} g."))
        skins = []
        for k, (label, soak) in enumerate(zip((t("細骨材", "Fine aggregate"), t("粗骨材", "Coarse aggregate")), soaks)):
            pair = [c for c in found[2 * k:2 * k + 2] if c]
            if not pair:
                skins.append(None)
                continue
            water, skin = (Soil.near(sum(c[key] for c in pair) / len(pair), digits) for key, digits in (("water", 2), ("skin", 1)))
            skins.append(skin)
            text = f"{label}: " + t(f"含水率 <b>{water:.2f}%</b>　表面水率 <b>{skin:.1f}%</b>", f"total moisture <b>{water:.2f}%</b>, surface moisture <b>{skin:.1f}%</b>")
            if len(pair) == 2:
                fine = all(abs(c["water"] - sum(x["water"] for x in pair) / 2) <= LIMIT + 1e-9 for c in pair)
                for c in pair:
                    c["mark"] = "OK" if fine else "NG"
                text += f"　<span style='color:{GOOD if fine else BAD};'>" + (t("2回の差は範囲内", "the two tests agree") if fine else t("2回の差が大きいので、はかり直してください", "the two tests differ too much; repeat them")) + "</span>"
            else:
                notes.append(t(f"{label}: 正式には2回はかって平均します。", f"{label}: two tests are required for a formal result."))
            lines.append(text)
            if soak <= 0:
                notes.append(t(f"{label}: ②で吸水率を入れてください。今は 0% で計算しています。", f"{label}: enter the absorption in tab 2. It is 0% now."))
            if skin < 0:
                notes.append(t(f"{label}: 表面水率が − です。骨材が乾いていて、練り混ぜる水を吸います。", f"{label}: negative surface moisture. The dry aggregate will absorb mixing water."))
        mix = {"W": self.spin_w.value(), "C": self.spin_c.value(), "S": self.spin_s.value(), "G": self.spin_g.value()}
        if mix["W"] > 0 and mix["S"] + mix["G"] > 0 and any(s is not None for s in skins):
            missing = [n for n, s, amount in ((t("細骨材", "fine aggregate"), skins[0], mix["S"]), (t("粗骨材", "coarse aggregate"), skins[1], mix["G"])) if s is None and amount > 0]
            if missing:
                notes.append(t(f"{'・'.join(missing)}の水分がまだないので、表面水率 0% として配合を直しています。",
                               f"No moisture for the {' and '.join(missing)} yet, so 0% surface moisture is used."))
            a, b = self.spin_big.value(), self.spin_little.value()
            site = Soil.site_mix(mix, a, b, skins[0] or 0.0, skins[1] or 0.0)
            if min(site["S0"], site["G0"], site["W"]) < 0:
                notes.append(t("現場配合の量が − になります。示方配合と粒の割合を確かめてください。", "A batch amount becomes negative. Check the mix design and the particle percentages."))
            else:
                self.mixed = mix, site, self.spin_batch.value()
                lines.append(t(f"<b>現場配合（1 m³）</b>: 水 {site['W']:.0f}・セメント {site['C']:.0f}・細骨材 {site['S']:.0f}・粗骨材 {site['G']:.0f} kg"
                               f"（示方配合の水 {mix['W']:.0f} kg から {site['W'] - mix['W']:+.0f} kg）",
                               f"<b>Batch weights (1 m³)</b>: water {site['W']:.0f}, cement {site['C']:.0f}, fine {site['S']:.0f}, coarse {site['G']:.0f} kg "
                               f"(water {site['W'] - mix['W']:+.0f} kg from {mix['W']:.0f} kg)"))
                volume = self.spin_batch.value()
                if abs(volume - 1.0) > 1e-9:
                    lines.append(t(f"<b>1回分（{volume:g} m³）</b>: ", f"<b>One batch ({volume:g} m³)</b>: ")
                                 + t(f"水 {site['W'] * volume:.1f}・セメント {site['C'] * volume:.1f}・細骨材 {site['S'] * volume:.1f}・粗骨材 {site['G'] * volume:.1f} kg",
                                     f"water {site['W'] * volume:.1f}, cement {site['C'] * volume:.1f}, fine {site['S'] * volume:.1f}, coarse {site['G'] * volume:.1f} kg"))
        if not lines and not notes:
            lines.append(t("はかった質量を表に入れてください。「見本を入れる」で、使い方を試せます。", "Enter the measured masses. \"Fill in a sample\" shows how it works."))
        return found, lines, notes

    def extra_rows(self):
        rows = []
        if self.mixed:
            mix, site, volume = self.mixed
            rows.append([(x, "head") for x in (t("配合", "Mix"), t("単位", "Unit"), t("示方配合", "Mix design"), t("現場配合 1 m³", "Batch, 1 m³"), t(f"1回分 {volume:g} m³", f"Batch, {volume:g} m³"))])
            for key, name in (("W", t("水", "Water")), ("C", t("セメント", "Cement")), ("S", t("細骨材", "Fine aggregate")), ("G", t("粗骨材", "Coarse aggregate"))):
                rows.append([(name, "cell"), ("kg", "center"), (round(mix[key], 1), "metre"), (round(site[key], 1), "strong"), (round(site[key] * volume, 2), "metre")])
            rows.append([])
        return rows + [[(x, "note")] for x in (
            t("含水率 Z =（乾かす前 − 乾かした後）÷ 乾かした後 × 100、表面水率 H =（Z − Q）÷（1 + Q/100）", "Z = (before - after) / after x 100. H = (Z - Q) / (1 + Q/100)"),
            t("計算と数字の丸め方は JIS A 1125 によります。質量が変わらなくなるまで、混ぜながら乾かし、冷ましてからはかってください。",
              "Calculated and rounded according to JIS A 1125. Stir while drying until the mass stays constant, and let it cool before weighing."))]

    def sample(self, *_args):
        for box, value in ((self.spin_soak_s, 1.80), (self.spin_soak_g, 0.90), (self.spin_w, 165.0), (self.spin_c, 300.0), (self.spin_s, 780.0), (self.spin_g, 1080.0)):
            box.setValue(value)
        self.fill({"a": ["862.4", "874.9", "3105.0", "3122.0"], "b": ["833.1", "845.6", "3062.0", "3078.0"], "c": ["320.0", "320.0", "820.0", "820.0"]})


class Tool_CalcAggregateWater:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "aggregate_water.png").replace("\\", "/"),
            "MenuText": "骨材の水分の計算（フライパン法）",
            "ToolTip": "砂や砂利をフライパンで乾かした前後の質量から、含水率と表面水率を計算します。コンクリートの現場配合にも直せます",
        }

    def Activated(self):
        show(WaterDialog(FreeCADGui.getMainWindow()))


FreeCADGui.addCommand("Construction_CalcAggregateWater", Tool_CalcAggregateWater())

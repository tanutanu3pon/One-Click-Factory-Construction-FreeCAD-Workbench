# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeBlockRetaining.py
"""コンクリートブロック積みの土留め（擁壁）を、線に沿って作る。転倒・滑動・地盤と、鉄筋・ブロックの強さを計算する"""
import math
import os
import textwrap

import FreeCADGui

import Core.CinderBlock as Block
import Core.SheetFile as SheetFile
from Core.Language import tr as _t
from Core.QtCompat import QtWidgets
from Tool.Construction.MakeBlockFence import GREEN, RED, BlockDialog, create, quantity_sheet, sizes_of
from Tool.Construction.MakeScaffold import selected_lines

SIZES = (10, 13, 16, 19, 22)
GAPS = (100.0, 150.0, 200.0, 250.0, 300.0)
# 土の種類: (名前), 重さ kN/m3, 内部摩擦角, 底の摩擦係数
SOILS = ((("砂利・砂", "Gravel or sand"), 18.0, 30.0, 0.5), (("砂質土", "Sandy soil"), 17.0, 25.0, 0.4), (("シルト・粘土が多い土", "Silty or clayey soil"), 16.0, 20.0, 0.3))
PLACES = {"stem": ("たて壁の付け根", "Foot of the wall"), "toe": ("底版（前へ出た所）", "Base, toe side"), "heel": ("底版（土の側へ出た所）", "Base, heel side")}


def case_name(r):
    return _t(f"地震のとき（水平震度 {r['quake']:g}）", f"Earthquake (seismic coefficient {r['quake']:g})") if r["quake"] else _t("ふだん（常時）", "Normal")


def _least(x):
    return _t(f"{x:g} 以上", f"{x:g} or more")


def _most(x, digits=2):
    return _t(f"{x:.{digits}f} 以下", f"{x:.{digits}f} or less")


def verdicts(r):
    """安定: [(項目, 値, 限度の言葉, 単位, よいか), ...]"""
    g = r["good"]
    return [(_t("転倒の安全率", "Overturning safety factor"), r["over"], _least(r["over_min"]), "", g["over"]),
            (_t("力の中心のずれ", "Eccentricity"), abs(r["e"]), _most(r["e_max"], 3), "m", g["e"]),
            (_t("滑動の安全率", "Sliding safety factor"), r["slide"], _least(r["slide_min"]), "", g["slide"]),
            (_t("地面の反力（最大）", "Largest bearing pressure"), r["q"], _most(r["q_max"], 0), "kN/m²", g["q"])]


def strengths(r):
    """断面の強さ: [(場所, 項目, 値, 限度の言葉, 単位, よいか), ...]"""
    names = (("steel", ("鉄筋の引張", "Rebar tension")), ("concrete", ("コンクリートの圧縮", "Concrete compression")), ("shear", ("せん断", "Shear")))
    return [(_t(*PLACES[key]), _t(*name), r[key][part], _most(r[key][part + "_max"]), "N/mm²", r[key][part] <= r[key][part + "_max"])
            for key in PLACES if key in r for part, name in names]


def basis():
    return [
        _t("めやすの計算です。実際の工事では、構造の設計者に確かめてもらってください。宅地の擁壁や、高さ 2 m を超える擁壁は、許可や確認申請が要ることがあります。",
           "This is a guide. Have a structural engineer check the design before building. Permits may be required, for example over 2 m high in Japan."),
        _t("土圧は、底版のうしろの端に立てた面にはたらくとしています（ふだんはランキン、地震のときは物部・岡部の式）。前の土の抵抗と、壁面の摩擦は入れていません。",
           "Earth pressure acts on a vertical plane at the heel (Rankine; Mononobe-Okabe for earthquakes). Passive resistance and wall friction are ignored."),
        _t("水圧・斜めの盛土・地盤の全体すべりは入っていません。水抜き管と裏込め砕石で、水がたまらないようにしてください。",
           "Water pressure, sloping backfill and global stability are not included. Keep the backfill drained."),
        _t("断面は許容応力度法（鉄筋 SD295、ヤング係数の比 15）です。ブロックの殻も、中のコンクリートと一体ではたらくとしています。鉄筋の定着・継手は計算していません。型枠状ブロックは、メーカーの設計資料の値も確かめてください。",
           "Sections use allowable stress design (SD295 bars, modular ratio 15), with the block shells acting together with the fill. Bar anchorage and laps are not calculated. Check the maker's design data for form blocks."),
        _t("空洞ブロックで土を受けられるのは、土の高さの差が 400 mm までです。それより高いときは、型枠状ブロックを使ってください。",
           "Hollow blocks may retain at most 400 mm of soil. Use form blocks above that."),
    ]


def _number(x):
    return "∞" if math.isinf(x) else f"{x:.2f}"


def stability_sheet(v, r):
    """計算書のシート（1つの状態の分）"""
    def _row(name, value, unit, how=""):
        return [(name, "label"), (value if isinstance(value, str) else round(float(value), 3), "center" if isinstance(value, str) else "metre"), (unit, "center"), (how, "label")]

    head = [(h, "head") for h in (_t("項目", "Item"), _t("値", "Value"), _t("単位", "Unit"), _t("計算のしかた", "How it is calculated"))]
    load = v["load_quake"] if r["quake"] else v["load"]
    parts = {"slab": ("底版の重さ", "Weight of the base"), "wall": ("たて壁の重さ", "Weight of the wall"), "soil": ("底版の上の土の重さ", "Weight of soil on the base")}
    lines = [[(_t("土留めの計算書", "Retaining Wall Calculation"), "title")], [(case_name(r) + _t("・長さ 1 m あたり", ", per meter of length"), "note")], [], head,
             _row(_t("土の重さ γ", "Soil weight"), v["soil"], "kN/m³"), _row(_t("内部摩擦角 φ", "Friction angle"), v["angle"], "°"), _row(_t("地面の上の荷重 q", "Surcharge"), load, "kN/m²"),
             _row(_t("底の摩擦係数 μ", "Base friction"), v["rub"], ""), _row(_t("水平震度 k", "Seismic coefficient"), r["quake"], ""),
             _row(_t("土圧のかかる高さ H", "Height under pressure, H"), r["tall"], "m", _t("底版の下から、うしろの地面まで", "From the underside of the base to the soil surface")), _row(_t("底版の幅 B", "Base width, B"), r["base"], "m"),
             _row(_t("土圧係数 K", "Earth pressure coefficient, K"), r["k"], "", _t("物部・岡部", "Mononobe-Okabe") if r["quake"] else "K = tan²(45° - φ/2)"),
             _row(_t("土圧の合力 P", "Total earth pressure, P"), r["push"], "kN/m", "P = K (γH²/2 + qH)")]
    if r["quake"]:
        lines.append(_row(_t("壁と土にはたらく地震の力", "Seismic force on wall and soil"), r["inertia"], "kN/m", "k × V"))
    lines += [[], [(h, "head") for h in (_t("重さ", "Weight"), _t("値 kN/m", "Value, kN/m"), _t("前の端からの距離 m", "Distance from the toe, m"), _t("モーメント kN·m/m", "Moment, kN·m/m"))]]
    lines += [[(_t(*parts[key]), "label"), (round(w, 2), "metre"), (round(x, 3), "metre"), (round(w * x, 2), "metre")] for key, w, x, _y in r["parts"] if w > 0]
    lines += [[(_t("合計", "Total"), "bold"), (round(r["down"], 2), "metre"), ("", "center"), (round(r["resist"], 2), "metre")], [], head,
              _row(_t("倒そうとするモーメント Mo", "Overturning moment, Mo"), r["turn"], "kN·m/m", "K (γH³/6 + qH²/2)" + (" + k ΣWy" if r["quake"] else "")),
              _row(_t("ふんばるモーメント Mr", "Resisting moment, Mr"), r["resist"], "kN·m/m", "ΣWx")]
    lines += [[], [(h, "head") for h in (_t("安定", "Stability"), _t("値", "Value"), _t("限度", "Limit"), _t("計算のしかた", "How it is calculated"), _t("判定", "Result"))]]
    how = ("Mr / Mo", "e = B/2 - (Mr - Mo) / V", "μV / P" if not r["quake"] else "μV / (P + kV)", "V/B (1 + 6e/B)")
    lines += [[(a + (f" ({u})" if u else ""), "label"), (_number(b), "center"), (c, "center"), (h, "label"), ("OK" if ok else "NG", "strong")] for (a, b, c, u, ok), h in zip(verdicts(r), how)]
    lines += [[], [(h, "head") for h in (_t("断面の強さ", "Section strength"), _t("値", "Value"), _t("単位", "Unit"), _t("鉄筋", "Rebar"))]]
    for key in PLACES:
        if key in r:
            s = r[key]
            bar = f"D{v['bar']} @{v['bar_gap']:g}" if key == "stem" else f"D{v['slab_bar']} @{v['slab_gap']:g}"
            place = _t(*PLACES[key])
            lines += [_row(f"{place}: M", s["moment"], "kN·m/m", bar), _row(f"{place}: Q", s["force"], "kN/m", f"As = {s['area']:.0f} mm²/m"), _row(f"{place}: d", s["depth"], "mm")]
    lines += [[], [(h, "head") for h in (_t("場所", "Place"), _t("値 N/mm²", "Value, N/mm²"), _t("限度", "Limit"), _t("項目", "Item"), _t("判定", "Result"))]]
    lines += [[(a, "label"), (_number(c), "center"), (d, "center"), (b, "label"), ("OK" if ok else "NG", "strong")] for a, b, c, d, _u, ok in strengths(r)]
    lines.append([])
    for text in basis():                                    # 長い文は折り返す（紙の幅に合わせて縮まるのを防ぐ）
        rows = textwrap.wrap(text, 56 if max(map(ord, text)) > 0x3000 else 105)
        lines += [[(("・" if i == 0 else "　") + part, "note")] for i, part in enumerate(rows)]
    return SheetFile.Sheet(_t("計算書（地震）", "Calculation (seismic)") if r["quake"] else _t("計算書（常時）", "Calculation (normal)"), [38, 16, 24, 32, 10], lines, 0, False)


class BlockRetainingDialog(BlockDialog):
    MODE, OUT = Block.RETAIN, ("ブロック積み土留め.xlsx", "block_retaining_wall.xlsx")

    def __init__(self, edges, parent=None):
        super(BlockRetainingDialog, self).__init__(edges, _t("ブロック積み土留めを作る", "Block Retaining Wall"), _t("土留めを作る", "Create retaining wall"), parent)

    def pages(self):
        self.page(_t("壁と土", "Wall and soil"))
        self.combo_kind = self.combo(_t("ブロックの種類:", "Block type:"), [_t(*k[:2]) for k in Block.KINDS], 5)
        self.spin_soil_top = self.spin(_t("うしろの土の高さ（前の地面から）:", "Soil height above the front ground:"), 1000, 100, 4000, 100)
        self.spin_rows = self.spin(_t("段数（1段 200 mm）:", "Courses (200 mm each):"), 6, 1, 30, 1, "")
        self.spin_cap = self.spin(_t("笠木の高さ（0 = なし）:", "Cap height (0 = none):"), 0, 0, 200, 10)
        self.btn_guide = QtWidgets.QPushButton(_t("土の高さから、安定する寸法と鉄筋を入れる", "Find sizes and rebar that are stable"))
        self.btn_guide.clicked.connect(self.guide)
        self.form.addRow("", self.btn_guide)
        self.spin_drain = self.spin(_t("裏込め砕石の幅:", "Drainage stone width:"), 300, 0, 2000, 50)
        self.combo_weep = self.combo(_t("水抜き管:", "Weep pipes:"), [_t("なし", "None"), "φ50", "φ75", "φ100"], 2)
        self.spin_weep_gap = self.spin(_t("水抜き管の横の間隔:", "Weep pipe spacing:"), 2000, 400, 5000, 200)

        self.page(_t("底版と鉄筋", "Base and rebar"))
        self.combo_base = self.combo(_t("底版の形:", "Base shape:"), [_t(*b) for b in Block.BASES], 2)
        self.spin_toe = self.spin(_t("前へ出る長さ:", "Toe length:"), 250, 0, 5000, 50)
        self.spin_heel = self.spin(_t("土の側へ出る長さ:", "Heel length:"), 950, 0, 6000, 50)
        self.spin_slab = self.spin(_t("底版の厚さ:", "Base thickness:"), 200, 200, 1000, 50)
        self.spin_embed = self.spin(_t("根入れ（地面から底版の下まで）:", "Depth to the underside of the base:"), 350, 150, 2000, 50)
        self.spin_lean = self.spin(_t("均しコンクリートの厚さ:", "Lean concrete:"), 50, 0, 500, 10)
        self.spin_gravel = self.spin(_t("基礎砕石の厚さ:", "Crushed stone base:"), 150, 0, 1000, 50)
        sizes = [f"D{s}" for s in SIZES]
        self.combo_bar = self.combo(_t("縦筋の太さ:", "Vertical bar size:"), sizes, 1)
        self.combo_bar_gap = self.combo(_t("縦筋の間隔:", "Vertical bar spacing:"), ["200 mm", "400 mm"], 1)
        self.combo_back = self.combo(_t("縦筋の位置:", "Vertical bar position:"), [_t("土の側へ寄せる（強い）", "Near the soil side (stronger)"), _t("壁の中心", "Center of the wall")])
        self.spin_cover = self.spin(_t("土の側の面から、縦筋の中心まで:", "Soil face to bar center:"), 70, 40, 150, 5)
        self.combo_across = self.combo(_t("横筋の太さ:", "Horizontal bar size:"), sizes[:3])
        self.combo_across_gap = self.combo(_t("横筋の間隔:", "Horizontal bar spacing:"), ["200 mm", "400 mm"], 1)
        self.combo_slab_bar = self.combo(_t("底版の主筋の太さ:", "Main bar size in the base:"), sizes, 1)
        self.combo_slab_gap = self.combo(_t("底版の主筋の間隔:", "Main bar spacing in the base:"), [f"{g:g} mm" for g in GAPS], 3)

        self.layout_page(_t("土のある側:", "Soil side:"))

        self.page(_t("土と荷重", "Soil and load"))
        self.combo_soil = self.combo(_t("土の種類（値を入れます）:", "Soil type (fills in values):"), [_t(*s[0]) for s in SOILS], 0, self._soil)
        self.spin_soil = self.spin(_t("うしろの土の重さ γ:", "Soil weight:"), 18, 10, 25, 0.5, " kN/m³", 1)
        self.spin_angle = self.spin(_t("土の内部摩擦角 φ:", "Friction angle:"), 30, 15, 45, 1, "°", 1)
        self.spin_rub = self.spin(_t("底の摩擦係数 μ:", "Base friction:"), 0.5, 0.2, 0.8, 0.05, "", 2)
        self.spin_bearing = self.spin(_t("地面が支えられる力（許容支持力度）:", "Allowable bearing pressure:"), 100, 20, 1000, 10, " kN/m²")
        self.spin_load = self.spin(_t("地面の上の荷重 q:", "Surcharge:"), 10, 0, 100, 1, " kN/m²", 1)
        self.chk_quake = self.check(_t("地震のときも確かめる", "Also check earthquake loads"), False)
        self.spin_quake = self.spin(_t("水平震度:", "Seismic coefficient:"), 0.2, 0.05, 0.3, 0.05, "", 2)
        self.spin_load_quake = self.spin(_t("地震のときの荷重 q:", "Surcharge in an earthquake:"), 5, 0, 100, 1, " kN/m²", 1)
        self.combo_strength = self.combo(_t("ブロックに詰めるコンクリートの強さ:", "Fill concrete strength:"), ["18 N/mm²", "21 N/mm²", "24 N/mm²"])
        self.combo_base_strength = self.combo(_t("底版のコンクリートの強さ:", "Base concrete strength:"), ["18 N/mm²", "21 N/mm²", "24 N/mm²"], 1)

        self.page(_t("計算の結果", "Results"))
        self.lbl_stable = QtWidgets.QLabel()
        self.form.addRow(self.lbl_stable)
        self.note("<br>".join(basis()))

    def _soil(self, *_args):
        _name, weight, angle, rub = SOILS[self.combo_soil.currentIndex()]
        self.spin_soil.setValue(weight)
        self.spin_angle.setValue(angle)
        self.spin_rub.setValue(rub)
        self.later()

    def get_values(self):
        v = self.common_values()
        strong = (18.0, 21.0, 24.0)
        v.update({
            "kind": self.combo_kind.currentIndex(), "soil_top": self.spin_soil_top.value(), "rows": int(self.spin_rows.value()), "cap": self.spin_cap.value(), "lip": 0.0, "wing": False, "wing_down": 0, "wing_long": 0.0,
            "drain": self.spin_drain.value(), "weep": (0.0, 50.0, 75.0, 100.0)[self.combo_weep.currentIndex()], "weep_gap": self.spin_weep_gap.value(), "base": self.combo_base.currentIndex(),
            "toe": self.spin_toe.value(), "heel": self.spin_heel.value(), "slab": self.spin_slab.value(), "embed": self.spin_embed.value(), "lean": self.spin_lean.value(), "gravel": self.spin_gravel.value(),
            "bar": SIZES[self.combo_bar.currentIndex()], "bar_gap": (200.0, 400.0)[self.combo_bar_gap.currentIndex()], "bar_back": self.combo_back.currentIndex() == 0, "bar_cover": self.spin_cover.value(),
            "across": SIZES[self.combo_across.currentIndex()], "across_gap": (200.0, 400.0)[self.combo_across_gap.currentIndex()], "slab_bar": SIZES[self.combo_slab_bar.currentIndex()],
            "slab_gap": GAPS[self.combo_slab_gap.currentIndex()], "soil": self.spin_soil.value(), "angle": self.spin_angle.value(), "rub": self.spin_rub.value(), "bearing": self.spin_bearing.value(),
            "load": self.spin_load.value(), "quake": self.spin_quake.value() if self.chk_quake.isChecked() else 0.0, "load_quake": self.spin_load_quake.value(),
            "strength": strong[self.combo_strength.currentIndex()], "base_strength": strong[self.combo_base_strength.currentIndex()],
        })
        return v

    def enable(self, v):
        self.spin_toe.setEnabled(v["base"] != 0)
        self.spin_heel.setEnabled(v["base"] != 1)
        self.spin_cover.setEnabled(v["bar_back"])
        self.spin_weep_gap.setEnabled(v["weep"] > 0)
        for box in (self.spin_quake, self.spin_load_quake):
            box.setEnabled(self.chk_quake.isChecked())

    def guide(self):
        found = Block.suggest(self.get_values())
        if found is None:
            QtWidgets.QMessageBox.information(self, _t("めやすが見つかりません", "No suggestion"), _t(
                "この条件では、厚さ 250 mm のブロックまで試しても、安定と強さの両方を満たせませんでした。\n「土と荷重」の値と、底版の形を見直してください。高い土留めには「L形擁壁を作る」を使ってください。",
                "No design up to 250 mm blocks met both stability and strength.\nReview the soil, load and base shape, or use the L-shaped wall tool for tall walls."))
            return
        self.busy = True
        for box, value in ((self.combo_kind, found["kind"]), (self.combo_bar, SIZES.index(found["bar"])), (self.combo_bar_gap, (200.0, 400.0).index(found["bar_gap"])),
                           (self.combo_slab_bar, SIZES.index(found["slab_bar"])), (self.combo_slab_gap, GAPS.index(found["slab_gap"]))):
            box.setCurrentIndex(value)
        for box, key in ((self.spin_rows, "rows"), (self.spin_slab, "slab"), (self.spin_toe, "toe"), (self.spin_heel, "heel")):
            box.setValue(found[key])
        self.busy = False
        self.timer.stop()
        self.refresh()

    def judge(self, v, bad):
        if bad:
            self.lbl_stable.setText("")
            return
        lines, failed = [], []
        for r in Block.cases(v):
            lines.append(f"<b>{case_name(r)}</b>")
            for name, value, limit, unit, ok in verdicts(r) + [(f"{a}: {b}", c, d, u, ok) for a, b, c, d, u, ok in strengths(r)]:
                lines.append(f"{name}: <b>{_number(value)}</b> {unit}（{limit}） " + (f"<span style='color:{GREEN};'>OK</span>" if ok else f"<span style='color:{RED};'>NG</span>"))
                if not ok and name not in failed:
                    failed.append(name)
            lines.append("")
        self.lbl_stable.setText("<br>".join(lines))
        words = []
        if not Block.form(v) and v["soil_top"] > Block.HOLLOW_SOIL:
            words.append(_t(f"空洞ブロックで受けられる土の高さは {Block.HOLLOW_SOIL:g} mm までです。型枠状ブロックを選んでください。", f"Hollow blocks may retain only {Block.HOLLOW_SOIL:g} mm of soil. Choose form blocks."))
        if not Block.form(v) and v["bar_gap"] < 400:
            words.append(_t("空洞ブロックに 200 mm 間隔の縦筋は入れにくいです。", "Vertical bars at 200 mm are hard to fit in hollow blocks."))
        holes = sum(len(getattr(w, "pipes", ())) for w in self.walls)
        area = sum(w.long for w in self.walls) * v["soil_top"] / 1e6
        if v["soil_top"] > 500 and (v["weep"] < 75 or area > 3.05 * holes):
            words.append(_t("水抜き管は、3 m² に1か所以上、内径 75 mm 以上が決まりです。", "Japanese rules ask for one weep pipe per 3 m², 75 mm or larger."))
        if failed:
            words.append(_t(f"計算を満たしていません（{'・'.join(failed)}）。「安定する寸法と鉄筋を入れる」ボタンで直せます。", f"The calculation is not met ({', '.join(failed)}). Use the button that finds stable sizes."))
        self.lbl_check.setText(f"<span style='color:{RED};'>" + "<br>".join(words) + "</span>" if words else _t("計算を満たしています（めやす）。工事の前に、設計者に確かめてください。", "The calculation is met (guide). Have an engineer check it before building."))

    def write(self, path, q, v):
        SheetFile.save(path, [quantity_sheet(_t("ブロック積み土留めの数量表", "Block Retaining Wall Quantities"), q, v, sizes_of(v))] + [stability_sheet(v, r) for r in Block.cases(v)])


class Tool_MakeBlockRetaining:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "block_retaining.png").replace("\\", "/"),
            "MenuText": "ブロック積み土留めを作る",
            "ToolTip": "選んだ線に沿って、コンクリートブロック積みの土留め（擁壁）を作ります。転倒・滑動・地盤・鉄筋の強さを計算して、計算書をExcelに出します",
        }

    def Activated(self):
        dlg = BlockRetainingDialog(selected_lines(), parent=FreeCADGui.getMainWindow())
        if dlg.exec() == QtWidgets.QDialog.Accepted:
            v = dlg.get_values()
            long = sum(w.long for w in dlg.walls) / 1000
            create(dlg.walls, v, _t("ブロック積み土留めを作る", "Block Retaining Wall"), _t(f"ブロック積み土留め（土の高さ {v['soil_top']:g}・{long:,.1f} m）", f"Block retaining wall (soil {v['soil_top']:g}, {long:,.1f} m)"), "BlockRetaining")

    def IsActive(self):
        return True


FreeCADGui.addCommand("Construction_MakeBlockRetaining", Tool_MakeBlockRetaining())

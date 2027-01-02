# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/CalcPlankWall.py
"""板柵土留めの計算。杭と横板の自立式の土留めを計算して立体にし、数量表と計算書を Excel に出す

掘った側の地面が z = 0、土留めの向きが x、土の側が +y
"""
import datetime
import math

import FreeCAD
import FreeCADGui
import Part

import Core.MakeKit as Kit
import Core.PlankWall as Wall
import Core.RoadKit as Road
import Core.SheetFile as SheetFile
from Core.MakeKit import t, vec
from Core.QtCompat import QtWidgets

TIMBER, LOGS = (0.78, 0.60, 0.38), (0.62, 0.45, 0.28)
SHEET = (0.25, 0.27, 0.30)


def wood_names():
    return [t("木の板（まつ）", "Timber (pine)"), t("木の板（すぎ）", "Timber (cedar)"), t("コンクリートの柵板（メーカーの値）", "Concrete planks (maker's value)"), t("そのほか（許容値を自分で入れる）", "Other (enter the allowable values)")]


def family_names():
    return [t("木の杭（丸太）", "Timber logs"), t("H形鋼", "H-beams"), t("鋼管（単管など）", "Steel pipes")]


def build(v, post, step=None):
    """寸法は mm に直して作る"""
    q = Wall.amounts(v, post)
    k = 1000.0
    H, deep, over, a = v["H"] * k, v["deep"] * k, v["over"] * k, q["step"] * k
    th, bh = v["thick"] * k, v["board"] * k
    xs = [i * a for i in range(q["posts"])]
    if v["family"] == Wall.HSTEEL:
        h, b, tw, tf = post["h"], post["b"], post["tw"], post["tf"]
        ring = [(-b / 2, -h / 2), (b / 2, -h / 2), (b / 2, -h / 2 + tf), (tw / 2, -h / 2 + tf), (tw / 2, h / 2 - tf), (b / 2, h / 2 - tf), (b / 2, h / 2), (-b / 2, h / 2), (-b / 2, h / 2 - tf), (-tw / 2, h / 2 - tf), (-tw / 2, -h / 2 + tf), (-b / 2, -h / 2 + tf)]
        one = Kit.plate(ring, H + over + deep, -deep)
        y0, slack = -h / 2 + tf, tw / 2 + 10         # 板は、前のフランジの裏に当てて落とし込む
        color = Road.STEEL
    else:
        r = post["D"] * k / 2
        if v["family"] == Wall.PIPE:
            one = Part.makeCylinder(r, H + over + deep, vec(0, 0, -deep)).cut(Part.makeCylinder(r - post["th"], H + over + deep + 2, vec(0, 0, -deep - 1)))
            color = Road.STEEL
        else:                                        # 先をとがらせた丸太
            import Core.Lathe as Lathe
            tip = min(2.0 * r, 0.3 * deep)
            one = Lathe.turned([("line", (0, -deep)), ("line", (r, -deep + tip)), ("line", (r, H + over - 8)), ("line", (r - 8, H + over)), ("line", (0, H + over))])
            color = LOGS
        y0, slack = r, 2.0                           # 板は、杭の裏に当てて、杭のまん中で継ぐ
    rows = [("Wall_Post", t("杭", "Posts"), Part.makeCompound([one.translated(vec(x, 0, 0)) for x in xs]), color)]
    slat = Part.makeBox(a - 2 * slack, th, bh - 3, vec(slack, y0, 0))
    rows.append(("Wall_Board", t("横板", "Planks"), Part.makeCompound([slat.translated(vec(x, 0, j * bh)) for x in xs[:-1] for j in range(q["rows"])]), Road.LIGHT if v["wood"] == Wall.CONCRETE else TIMBER))
    top, back, long_ = q["rows"] * bh, y0 + th, q["bays"] * a
    if v["sheet"]:
        rows.append(("Wall_Sheet", t("吸出し防止材", "Filter fabric"), Part.makeBox(long_, 5, top, vec(0, back, 0)), SHEET))
        back += 5
    if v["back"] > 0:
        rows.append(("Wall_Gravel", t("裏込めの砕石", "Backfill gravel"), Part.makeBox(long_, v["back"] * k, top, vec(0, back, 0)), Road.STONE))
        back += v["back"] * k
    if v["show"]:                                    # 背面の土（見本）
        rows.append(("Wall_Soil", t("背面の土", "Soil behind"), Part.makeBox(long_, max(600.0, H), top, vec(0, back, 0)), (0.55, 0.42, 0.30), 40))
    return rows


class PlankWallDialog(Kit.KitDialog):
    PICTURE = (420, 380)

    def __init__(self, parent=None):
        super(PlankWallDialog, self).__init__(t("板柵土留めの計算", "Plank Retaining Wall Design"), parent)
        self.answer = None
        self.page(t("形と荷重", "Shape and load"))
        self.spin_H = self.spin(t("土留めの高さ H:", "Retained height H:"), 1.0, 0.3, 3.0, 0.1, " m", 2)
        self.spin_L = self.spin(t("延長（長さ）L:", "Length L:"), 10, 1, 500, 1, " m", 2)
        self.spin_gap = self.spin(t("杭の間隔 a:", "Post spacing a:"), 1.0, 0.4, 2.5, 0.1, " m", 2)
        self.spin_load = self.spin(t("背面の上の荷重 q:", "Surcharge behind the wall q:"), 10, 0, 50, 1, " kN/m²")
        self.combo_use = self.combo(t("使い方:", "Use:"), [t("仮設（工事の間だけ）", "Temporary (during work)"), t("長く使う", "Long-term")])
        self.page(t("土", "Soil"))
        self.combo_soil = self.combo(t("土の種類（めやすの値が入ります）:", "Soil type (fills typical values):"), [t(s[0], s[1]) for s in Wall.SOILS])
        self.spin_soil = self.spin(t("単位体積重量 γ:", "Unit weight:"), 18, 10, 24, 0.5, " kN/m³")
        self.spin_phi = self.spin(t("内部摩擦角 φ:", "Friction angle:"), 30, 0, 45, 1, "°", 0)
        self.spin_stick = self.spin(t("粘着力 c:", "Cohesion c:"), 0, 0, 200, 5, " kN/m²")
        self.spin_N = self.whole(t("杭のまわりの N 値:", "SPT N-value around the posts:"), 10, 1, 50)
        self.spin_times = self.spin(t("杭を支える土の幅（杭の幅の何倍）:", "Soil width resisting a post (x post width):"), 3, 1, 3, 0.5, "")
        self.page(t("杭と板", "Posts and planks"))
        self.chk_auto = self.check(t("杭の太さ・板の厚さ・根入れを自動で決める", "Choose the post, plank and embedment automatically"), True)
        self.combo_family = self.combo(t("杭の種類:", "Post type:"), family_names())
        self.combo_post = self.combo(t("杭の大きさ:", "Post size:"), [p["name"] for p in Wall.posts(0)], 3)
        self.combo_log = self.combo(t("丸太の木:", "Log timber:"), [t("まつ", "Pine"), t("すぎ", "Cedar")])
        self.spin_deep = self.spin(t("根入れ D:", "Embedment D:"), 1.5, 0.3, 15, 0.1, " m", 2)
        self.spin_over = self.spin(t("杭を板より上に出す長さ:", "Post height above the planks:"), 0.1, 0, 1, 0.05, " m", 2)
        self.combo_wood = self.combo(t("横板の種類:", "Plank type:"), wood_names())
        self.combo_thick = self.combo(t("板の厚さ:", "Plank thickness:"), [f"{x} mm" for x in Wall.PLANKS], 1)
        self.spin_board = self.spin(t("板1枚の高さ:", "Plank height:"), 200, 100, 500, 10, decimals=0)
        self.spin_sa = self.spin(t("板の許容曲げ応力度（そのほか）:", "Allowable bending stress (other):"), 5, 0.5, 300, 0.5, " N/mm²")
        self.spin_E = self.spin(t("板のヤング係数（そのほか）:", "Young's modulus (other):"), 2000, 100, 210000, 500, " N/mm²", 0)
        self.spin_bm = self.spin(t("柵板の許容曲げモーメント（高さ 1 m あたり）:", "Allowable moment of the plank (per m height):"), 0, 0, 100, 0.5, " kN·m", 2)
        self.page(t("裏込めと図面", "Backfill and drawing"))
        self.spin_back = self.spin(t("裏込め砕石の厚さ:", "Backfill gravel thickness:"), 0.3, 0, 2, 0.1, " m", 2)
        self.chk_sheet = self.check(t("吸出し防止材を入れる", "Add filter fabric"), True)
        self.spin_sway = self.spin(t("許す変位（高さに対して）:", "Allowable deflection (of the height):"), 3, 0.5, 5, 0.5, " %")
        self.chk_show = self.check(t("背面の土も作る（見本）", "Also make the soil behind (for display)"))
        Road.unit_combo(self)
        self.form.addRow(QtWidgets.QLabel(t("根入れと変位は Chang の式、土圧はランキンの式です。", "Embedment and deflection: Chang's formula. Earth pressure: Rankine.")))
        btn = QtWidgets.QPushButton(t("数量表と計算書をExcelに出す", "Export quantities and calculation to Excel"))
        btn.clicked.connect(lambda *_: self.export())
        self.left.addWidget(btn)
        self.combo_soil.currentIndexChanged.connect(self.pick_soil)
        self.combo_family.currentIndexChanged.connect(self.pick_post)
        self.start()

    def pick_soil(self, *_args):
        row = Wall.SOILS[self.combo_soil.currentIndex()]
        was, self._ready = self._ready, False
        for box, x in zip((self.spin_soil, self.spin_phi, self.spin_stick, self.spin_N), row[2:]):
            box.setValue(x)
        self._ready = was
        self.refresh()

    def pick_post(self, *_args):
        was, self._ready = self._ready, False
        self.combo_post.clear()
        self.combo_post.addItems([p["name"] for p in Wall.posts(self.combo_family.currentIndex())])
        self.combo_post.setCurrentIndex(0)
        self._ready = was
        self.refresh()

    def values(self):
        return {"H": self.spin_H.value(), "L": self.spin_L.value(), "gap": self.spin_gap.value(), "load": self.spin_load.value(), "long_use": self.combo_use.currentIndex() == 1, "soil": self.spin_soil.value(), "phi": self.spin_phi.value(), "stick": self.spin_stick.value(), "N": self.spin_N.value(), "times": self.spin_times.value(),
                "auto": self.chk_auto.isChecked(), "family": self.combo_family.currentIndex(), "post": max(self.combo_post.currentIndex(), 0), "log_wood": self.combo_log.currentIndex(), "deep": self.spin_deep.value(), "over": self.spin_over.value(), "wood": self.combo_wood.currentIndex(), "thick": Wall.PLANKS[self.combo_thick.currentIndex()] / 1000,
                "board": self.spin_board.value() / 1000, "sa": self.spin_sa.value(), "E": self.spin_E.value(), "board_m": self.spin_bm.value(), "back": self.spin_back.value(), "sheet": self.chk_sheet.isChecked(), "sway": self.spin_sway.value(), "show": self.chk_show.isChecked(), "scale": Road.unit_of(self)}

    def _put(self, box, work):
        """自動で決めた値を、もう一度計算させずに入れる"""
        box.blockSignals(True)
        work(box)
        box.blockSignals(False)

    def status(self):
        v = self.values()
        self.answer = None
        for box in (self.combo_post, self.spin_deep):
            box.setEnabled(not v["auto"])
        self.combo_thick.setEnabled(not v["auto"] or v["wood"] == Wall.CONCRETE)
        self.combo_log.setEnabled(v["family"] == Wall.LOG)
        for box in (self.spin_sa, self.spin_E):
            box.setEnabled(v["wood"] == Wall.OTHER)
        self.spin_bm.setEnabled(v["wood"] == Wall.CONCRETE)
        if v["phi"] < 1 and v["stick"] <= 0:
            return [], [t("内部摩擦角か粘着力の、どちらかを入れてください。", "Enter a friction angle or a cohesion.")], False
        if v["L"] / v["gap"] > 300:
            return [], [t("杭が多すぎます。延長を分けてください。", "Too many posts. Split the length.")], False
        keep = v["thick"]
        v, post, b, r = Wall.solve(v)
        if v["wood"] == Wall.CONCRETE and v["auto"]:
            v["thick"] = keep
            b = Wall.plank(v, keep)
        if v["family"] == Wall.HSTEEL and v["thick"] * 1000 > post["h"] - 2 * post["tf"] - 2:
            return [], [t("板が厚くて、H形鋼のみぞに入りません。", "The plank is too thick for the H-beam groove.")], False
        if v["auto"]:
            self._put(self.combo_post, lambda q: q.setCurrentIndex(v["post"]))
            self._put(self.spin_deep, lambda q: q.setValue(v["deep"]))
            if v["wood"] != Wall.CONCRETE:
                self._put(self.combo_thick, lambda q: q.setCurrentIndex(Wall.PLANKS.index(int(round(v["thick"] * 1000)))))
        self.answer = v, post, b, r
        q = Wall.amounts(v, post)

        def _mark(good):
            return "<span style='color:#1b7a3d;'><b>OK</b></span> " if good else "<span style='color:#c62828;'><b>NG</b></span> "
        c = r["checks"]
        lines = ["<b>" + t(f"杭 {post['name']}、長さ {q['post_long']:.2f} m（根入れ {v['deep']:.2f} m）× {q['posts']} 本", f"Posts {post['name']}, {q['post_long']:.2f} m long ({v['deep']:.2f} m embedded) x {q['posts']}") + "</b>",
                 "<b>" + t(f"横板 厚さ {v['thick'] * 1000:g} mm、{q['rows']} 段、{q['boards']} 枚（{q['area']:.1f} m²）", f"Planks {v['thick'] * 1000:g} mm thick, {q['rows']} rows, {q['boards']} pcs ({q['area']:.1f} m²)") + "</b>",
                 t(f"杭1本が受ける土圧の合計: {r['P']:.2f} kN", f"Total earth pressure on one post: {r['P']:.2f} kN")]
        if b["sigma"] is None:
            lines.append((_mark(b["ok"]) if v["board_m"] > 0 else "") + t(f"柵板の曲げモーメント {b['m']:.2f} kN·m/m", f"Plank moment {b['m']:.2f} kN·m/m") + (t(f"（許容 {v['board_m']:g}）", f" (allowable {v['board_m']:g})") if v["board_m"] > 0 else ""))
        else:
            lines.append(_mark(b["ok"]) + t(f"板の曲げ {b['sigma']:.1f} N/mm²（{b['sa']:g} 以下）、せん断 {b['tau']:.2f}（{b['ta']:g} 以下）", f"Plank bending {b['sigma']:.1f} N/mm² (max {b['sa']:g}), shear {b['tau']:.2f} (max {b['ta']:g})"))
        lines += [_mark(c["bend"] and c["shear"]) + t(f"杭の曲げ {r['sigma']:.1f} N/mm²（{r['sa']:g} 以下）、せん断 {r['tau']:.2f}（{r['ta']:g} 以下）", f"Post bending {r['sigma']:.1f} N/mm² (max {r['sa']:g}), shear {r['tau']:.2f} (max {r['ta']:g})"),
                  _mark(c["deep"]) + t(f"根入れ {v['deep']:.2f} m（2.5/β = {r['need_b']:.2f} m 以上）", f"Embedment {v['deep']:.2f} m (at least 2.5/β = {r['need_b']:.2f} m)"),
                  _mark(c["safe"]) + t(f"つり合いの安全率 {r['safe']:.2f}（{Wall.SAFE} 以上）", f"Stability factor {r['safe']:.2f} (at least {Wall.SAFE})"),
                  _mark(c["sway"]) + t(f"頭の変位 {r['top']:.0f} mm（{r['limit']:.0f} mm 以下）", f"Top deflection {r['top']:.0f} mm (max {r['limit']:.0f} mm)")]
        notes = []
        if not r["ok"] and not (v["wood"] == Wall.CONCRETE and v["board_m"] <= 0 and all(x for k, x in c.items() if k != "plank")):
            notes.append("<b>" + (t("この条件では、いちばん大きい部材でも足りません。杭の間隔をせまくするか、杭の種類を変えるか、切梁・控えのある土留めにしてください。", "Even the largest member is not enough. Use closer posts, another post type, or a braced wall.") if v["auto"] else t("NG の所があります。部材を大きくするか、自動で決めてください。", "Some checks fail. Use larger members or choose automatically.")) + "</b>")
        if v["wood"] == Wall.CONCRETE and v["board_m"] <= 0:
            notes.append(t("柵板の許容曲げモーメントを、メーカーの資料から入れてください。板の判定ができません。", "Enter the plank's allowable moment from the maker's data. The plank is not judged yet."))
        if v["H"] > 2 and v["long_use"]:
            notes.append(t("高さ 2 m をこえる擁壁は、建築基準法の確認申請が要ります。", "In Japan, retaining walls over 2 m high need a building permit."))
        elif v["H"] > 1.5:
            notes.append(t("自立式の板柵は、低い土留めに向いています。高いときは、ほかの工法とくらべてください。", "Cantilever plank walls suit low heights. Compare other methods for taller walls."))
        if v["long_use"] and v["family"] == Wall.LOG:
            notes.append(t("木の杭は、地面の近くから腐ります。防腐処理と、取りかえの時期を決めてください。", "Timber posts rot near the ground line. Use treated wood and plan replacement."))
        notes.append(t("地下水と地震は計算していません。水がたまらないように、水抜きをしてください。土の値は、土質試験で確かめてください。", "Groundwater and earthquakes are not included. Provide drainage and confirm the soil values by testing."))
        return lines, notes, True

    def paint(self, painter, width, height):
        if self.answer is None:
            return
        v, post, _b, r = self.answer
        H, D, over = v["H"], v["deep"], v["over"]
        w, th = post["deep"], v["thick"]
        y0 = w / 2 if v["family"] != Wall.HSTEEL else -w / 2 + post["tf"] / 1000
        back = y0 + th
        near, far = -max(0.9, 0.45 * (H + D)), back + v["back"] + max(1.0, 0.5 * (H + D))
        high = H + over + 0.35
        place, k = Kit.fit([(near, -D - 0.25), (far, high)], width, height, 10)
        Kit.polygon(painter, place, Kit.box(near, -D - 0.25, far, 0), (222, 205, 180), None)
        Kit.polygon(painter, place, Kit.box(back, 0, far, H), (222, 205, 180), None)
        if v["back"]:
            Kit.polygon(painter, place, Kit.box(back, 0, back + v["back"], H), (176, 168, 156))
        Kit.polygon(painter, place, Kit.box(-w / 2, -D, w / 2, H + over), (150, 110, 70) if v["family"] == Wall.LOG else (176, 184, 194))
        n = max(1, int(math.ceil(H / v["board"] - 1e-9)))
        for j in range(n):
            Kit.polygon(painter, place, Kit.box(y0, j * v["board"], back, min((j + 1) * v["board"], n * v["board"]) - 0.005), (214, 170, 112) if v["wood"] != Wall.CONCRETE else (206, 206, 202))
        if v["load"] > 0:                            # 上の荷重
            x = back + 0.1
            while x < far - 0.05:
                Kit.polyline(painter, place, [(x, H + 0.28), (x, H + 0.03)], (200, 60, 50), 1)
                Kit.polygon(painter, place, [(x, H), (x - 0.03, H + 0.08), (x + 0.03, H + 0.08)], (200, 60, 50), None)
                x += 0.2
            Kit.polyline(painter, place, [(back + 0.1, H + 0.28), (far, H + 0.28)], (200, 60, 50), 1)
        big = max(Wall.active(v, H), 1e-6)           # 主働土圧の形
        m = 0.55 * (far - back) / big
        ring = [(back, H)] + [(back + m * Wall.active(v, H * i / 20), H - H * i / 20) for i in range(21)] + [(back, 0)]
        Kit.polygon(painter, place, ring, (236, 150, 130), (190, 70, 60))
        Kit.words(painter, place, k, back + m * big * 0.45, H * 0.14, (far - back) * 0.5, 0.11 * (H + D) ** 0.5, f"{big:.1f} kN/m²", (150, 30, 30))
        Kit.polyline(painter, place, [(near, 0), (-w / 2, 0)], (90, 70, 50), 2)
        x = near * 0.6
        for a, b, text in ((0, H, f"H = {H:g} m"), (-D, 0, f"D = {D:.2f} m")):
            Kit.polyline(painter, place, [(x, a), (x, b)], (30, 90, 170), 1)
            Kit.words(painter, place, k, x, (a + b) / 2, -near * 0.95, 0.1 * (H + D) ** 0.5, text, (30, 90, 170))

    # ---- 書き出し
    def export(self):
        self.refresh()
        if self.answer is None:
            QtWidgets.QMessageBox.warning(self, str(self.windowTitle()), t("先に、計算できる値を入れてください。", "Enter valid values first."))
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, t("数量表と計算書をExcelに出す", "Export quantities and calculation to Excel"), t("板柵土留め.xlsx", "plank_wall.xlsx"), "Excel (*.xlsx)")
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            SheetFile.save(path, [self.quantity_sheet(), self.sheet()])
        except OSError as e:
            FreeCAD.Console.PrintError(f"CalcPlankWall: {e}\n")
            QtWidgets.QMessageBox.warning(self, str(self.windowTitle()), t("保存できませんでした。同じ名前のファイルをExcelで開いていたら、閉じてからもう一度押してください。", "The file could not be saved. If it is open in Excel, close it and try again."))
            return
        QtWidgets.QMessageBox.information(self, str(self.windowTitle()), t(f"書き出しました。\n{path}", f"Saved.\n{path}"))

    def post_label(self, v, post):
        return f"{family_names()[v['family']]} {post['name']}"

    def quantity_sheet(self):
        v, post, _b, _r = self.answer
        q = Wall.amounts(v, post)
        ten = 10 / v["L"]
        rows = [[(t("板柵土留め 数量表", "Plank Wall Quantities"), "title")], [(t("工事名:", "Project:"), "bold"), None, (t("場所:", "Location:"), "bold"), None], [(t(f"作成日: {datetime.date.today():%Y/%m/%d}", f"Date: {datetime.date.today():%Y-%m-%d}"), "note")], [],
                [(h, "head") for h in (t("名称", "Item"), t("規格", "Specification"), t("単位", "Unit"), t(f"全体（{v['L']:g} m）", f"Total ({v['L']:g} m)"), t("10 m あたり", "Per 10 m"), t("計算の中身", "Basis"))]]

        def _row(name, spec, unit, value, basis, per=True):
            whole = isinstance(value, int)
            rows.append([(name, "cell"), (spec, "cell"), (unit, "center"), (value if whole else round(float(value), 4), "center" if whole else "metre"), (round(value * ten, 4), "metre") if per else ("-", "center"), (basis, "cell")])
        _row(t("杭", "Posts"), self.post_label(v, post) + f"  L={q['post_long']:.2f} m", t("本", "pcs"), q["posts"], f"{v['L']:g} / {q['step']:.3f} + 1", False)
        _row(t("杭の延長", "Total post length"), "", "m", q["post_sum"], f"{q['post_long']:.2f} × {q['posts']}")
        if q["post_m3"] is not None:
            _row(t("杭の材積", "Post timber"), "", "m³", q["post_m3"], "π D² / 4 × " + t("延長", "length"))
        _row(t("杭の質量", "Post mass"), "", "kg", q["post_kg"], f"{q['post_kg'] / q['post_sum']:.2f} kg/m × {q['post_sum']:.2f}")
        _row(t("杭打ち", "Driving posts"), t(f"根入れ {v['deep']:.2f} m", f"{v['deep']:.2f} m deep"), t("本", "pcs"), q["posts"], "", False)
        _row(t("横板", "Planks"), f"{str(self.combo_wood.currentText())}  {v['thick'] * 1000:g} × {v['board'] * 1000:g} × {q['step'] * 1000:.0f} mm", t("枚", "pcs"), q["boards"], t(f"{q['rows']} 段 × {q['bays']} 間", f"{q['rows']} rows x {q['bays']} bays"), False)
        _row(t("横板の面積", "Plank area"), "", "m²", q["area"], f"{q['rows'] * v['board']:.2f} × {v['L']:g}")
        _row(t("横板の体積", "Plank volume"), "", "m³", q["board_m3"], f"{q['area']:.3f} × {v['thick']:g}")
        if q["sheet"]:
            _row(t("吸出し防止材", "Filter fabric"), "", "m²", q["sheet"], f"({v['H']:g} + 0.3) × {v['L']:g}")
        if q["gravel"]:
            _row(t("裏込めの砕石", "Backfill gravel"), t(f"厚さ {v['back']:g} m", f"{v['back']:g} m thick"), "m³", q["gravel"], f"{v['H']:g} × {v['L']:g} × {v['back']:g}")
        rows += [[], [(t("・釘や金物、ロス、床掘りと埋め戻しは入れていません。発注者の数量算出要領に合わせて直してください。", "Nails, fittings, waste, excavation and backfilling are not included. Adjust to the client's measurement rules."), "note")]]
        return SheetFile.Sheet(t("数量表", "Quantities"), [22, 44, 9, 15, 15, 34], rows, 0, True)

    def sheet(self):
        v, post, b, r = self.answer
        rows = [[(t("板柵土留め 計算書", "Plank Wall Calculation"), "title")], [(t("工事名:", "Project:"), "bold"), None, (t("場所:", "Location:"), "bold"), None], []]

        def _part(title):
            rows.append([(title, "bold")])
            rows.append([(x, "head") for x in (t("項目", "Item"), t("値", "Value"), t("単位", "Unit"), t("式・説明", "Formula / note"))])

        def _row(name, value, unit="", text="", strong=False):
            style = ("strong" if strong else "metre") if isinstance(value, float) else "center"
            rows.append([(name, "cell"), (round(value, 4) if isinstance(value, float) else value, style), (unit, "center"), (text, "cell")])

        def _judge(good):
            _row(t("判定", "Result"), "OK" if good else "NG")
        c, clay = r["checks"], v["stick"] > 0
        ka, kp = math.tan(math.radians(45 - v["phi"] / 2)) ** 2, math.tan(math.radians(45 + v["phi"] / 2)) ** 2
        use = t("長く使うときの値", "long-term value") if v["long_use"] else t("仮設の値", "temporary value")
        _part(t("1. 条件", "1. Conditions"))
        for name, value, unit in ((t("土留めの高さ H", "Retained height H"), v["H"], "m"), (t("延長 L", "Length L"), v["L"], "m"), (t("杭の間隔 a", "Post spacing a"), v["gap"], "m"), (t("背面の上の荷重 q", "Surcharge q"), v["load"], "kN/m²"), (t("土の単位体積重量 γ", "Soil unit weight"), v["soil"], "kN/m³"),
                                  (t("内部摩擦角 φ", "Friction angle"), v["phi"], "°"), (t("粘着力 c", "Cohesion c"), v["stick"], "kN/m²"), (t("N 値", "N-value"), v["N"], "")):
            _row(name, value, unit)
        _row(t("使い方", "Use"), str(self.combo_use.currentText()))
        rows.append([])
        _part(t("2. 土圧", "2. Earth pressure"))
        _row(t("主働土圧の係数 Ka", "Active coefficient Ka"), ka, "", "tan²(45° - φ/2)")
        text = "pa = Ka (γ z + q)" + (" - 2 c √Ka" + t("  ただし 0.3 γ z 以上", ", at least 0.3 γ z") if clay else "")
        _row(t("上の端の土圧（z = 0）", "Pressure at the top (z = 0)"), Wall.active(v, 0), "kN/m²", text)
        _row(t("掘った底の土圧（z = H）", "Pressure at the bottom (z = H)"), Wall.active(v, v["H"]), "kN/m²", text)
        _row(t("杭1本が受ける力 P", "Load on one post P"), r["P"], "kN", t("土圧の合計 × a", "Total pressure x a"), True)
        _row(t("掘った底から、力の位置まで h0", "Height of the resultant h0"), r["h0"], "m", "M0 / P")
        _row(t("掘った底での曲げモーメント M0", "Moment at the bottom M0"), r["M0"], "kN·m", "P × h0")
        rows.append([])
        _part(t("3. 横板", "3. Planks"))
        _row(t("種類と厚さ", "Type and thickness"), f"{str(self.combo_wood.currentText())} {v['thick'] * 1000:g} mm")
        _row(t("いちばん下の板にかかる土圧 p", "Pressure on the lowest plank p"), b["p"], "kN/m²", t(f"深さ {b['z']:.2f} m（板のまん中）", f"at {b['z']:.2f} m depth (plank center)"))
        _row(t("曲げモーメント M（高さ 1 m あたり）", "Moment M (per m height)"), b["m"], "kN·m", "p a² / 8")
        if b["sigma"] is None:
            _row(t("許容曲げモーメント", "Allowable moment"), v["board_m"] if v["board_m"] > 0 else t("未入力", "Not entered"), "kN·m", t("メーカーの資料の値", "Maker's data"))
            if v["board_m"] > 0:
                _judge(b["ok"])
        else:
            _row(t("曲げ応力度 σ", "Bending stress"), b["sigma"], "N/mm²", "M / (t² / 6)", True)
            _row(t("許容曲げ応力度", "Allowable bending stress"), b["sa"], "N/mm²", use if v["wood"] in Wall.WOOD else t("入力した値", "Entered value"))
            _row(t("せん断応力度 τ", "Shear stress"), b["tau"], "N/mm²", "1.5 × (p a / 2) / t", True)
            _row(t("許容せん断応力度", "Allowable shear stress"), b["ta"], "N/mm²", use if v["wood"] in Wall.WOOD else t("許容曲げ応力度の 1/10 とする", "Taken as 1/10 of the bending value"))
            _row(t("板のたわみ", "Plank deflection"), b["bend"], "mm", "5 p a⁴ / (384 E I)")
            _judge(b["ok"])
        rows.append([])
        _part(t("4. 杭", "4. Posts"))
        _row(t("杭", "Post"), self.post_label(v, post))
        _row(t("幅 D1", "Width D1"), post["D"], "m")
        _row(t("断面係数 Z", "Section modulus Z"), post["Z"] * 1e6, "cm³")
        _row(t("断面二次モーメント I", "Second moment I"), post["I"] * 1e8, "cm⁴")
        _row(t("ヤング係数 E", "Young's modulus E"), r["E"], "N/mm²")
        _row(t("地盤の変形係数 E0", "Soil modulus E0"), r["e0"], "kN/m²", t("2800 N と 210 c の小さいほう", "Smaller of 2800 N and 210 c") if clay else "2800 N")
        _row("kH0", r["k0"], "kN/m³", "E0 / 0.3")
        _row("η", r["eta"], "", t("a / D1（1〜4）", "a / D1 (1 to 4)"))
        _row(t("水平方向地盤反力係数 kH", "Horizontal subgrade reaction kH"), r["kh"], "kN/m³", "η kH0 (10 / 0.3)^(-3/4)")
        _row(t("杭の特性値 β", "Characteristic value β"), r["beta"], "1/m", "⁴√( kH D1 / (4 E I) )", True)
        _row(t("最大曲げモーメント Mmax", "Maximum moment Mmax"), r["M"], "kN·m", "P/(2β) √((1+2βh0)²+1) exp(-tan⁻¹(1/(1+2βh0)))", True)
        _row(t("その深さ（掘った底から）", "Its depth (below the bottom)"), r["where"], "m", "(1/β) tan⁻¹(1/(1+2βh0))")
        _row(t("曲げ応力度 σ", "Bending stress"), r["sigma"], "N/mm²", "Mmax / Z", True)
        _row(t("許容曲げ応力度", "Allowable bending stress"), r["sa"], "N/mm²", use)
        _row(t("せん断応力度 τ", "Shear stress"), r["tau"], "N/mm²", {Wall.LOG: "4/3 × P / A", Wall.HSTEEL: t("P / ウェブの断面積", "P / web area"), Wall.PIPE: "2 × P / A"}[v["family"]], True)
        _row(t("許容せん断応力度", "Allowable shear stress"), r["ta"], "N/mm²", use)
        _judge(c["bend"] and c["shear"])
        rows.append([])
        _part(t("5. 根入れ", "5. Embedment"))
        _row(t("2.5/β で要る長さ", "Length required by 2.5/β"), r["need_b"], "m", "2.5 / β")
        _row(t("つり合いで要る長さ", "Length required by balance"), r["need_m"] if r["need_m"] is not None else t("15 m でも足りない", "Over 15 m"), "m", t(f"安全率が {Wall.SAFE} になる長さ", f"Length giving a factor of {Wall.SAFE}"))
        _row(t("根入れ D", "Embedment D"), v["deep"], "m", "", True)
        _row(t("受働土圧の係数 Kp", "Passive coefficient Kp"), kp, "", "tan²(45° + φ/2)")
        _row(t("杭を支える土の幅", "Soil width resisting a post"), r["wide"], "m", t(f"杭の幅 × {v['times']:g}（杭の間隔まで）", f"Post width x {v['times']:g} (up to the spacing)"))
        _row(t("倒すモーメント", "Driving moment"), r["drive"], "kN·m", t("杭の先のまわり。P と、根入れ部の主働土圧（杭の幅の分）", "About the post toe: P and the active pressure on the embedded post"))
        _row(t("支えるモーメント", "Resisting moment"), r["hold"], "kN·m", "pp = Kp γ z" + (" + 2 c √Kp" if clay else ""))
        _row(t("安全率", "Safety factor"), r["safe"], "", t(f"{Wall.SAFE} 以上", f"{Wall.SAFE} or more"), True)
        _judge(c["deep"] and c["safe"])
        rows.append([])
        _part(t("6. 頭の変位", "6. Top deflection"))
        _row(t("掘った底の変位 δ1", "Deflection at the bottom δ1"), r["y1"], "mm", "(1 + β h0) P / (2 E I β³)")
        _row(t("掘った底の傾きによる変位 δ2", "Deflection from the slope δ2"), r["y2"], "mm", "(1 + 2 β h0) P H / (2 E I β²)")
        _row(t("底から上のたわみ δ3", "Bending above the bottom δ3"), r["y3"], "mm", t("底で固定した片持ちばり", "Cantilever fixed at the bottom"))
        _row(t("頭の変位 δ", "Top deflection δ"), r["top"], "mm", "δ1 + δ2 + δ3", True)
        _row(t("許す変位", "Allowable deflection"), r["limit"], "mm", t(f"H の {v['sway']:g} %", f"{v['sway']:g} % of H"))
        _judge(c["sway"])
        rows.append([])
        for x in (t("式は、自立式土留めの慣用計算法（ランキンの土圧と Chang の式）です。木と鋼の許容応力度は、仮設構造物の一般的な値です。発注者の基準で確かめてください。", "Conventional cantilever wall method (Rankine pressure and Chang's formula). Allowable stresses are common values for temporary works. Check the client's standard."),
                  t("地下水・地震・背面の斜面・近くの建物・すべりの全体の安定は、計算していません。専門の技術者が確かめてから使ってください。", "Groundwater, earthquakes, slopes behind, nearby buildings and overall stability are not included. Have a qualified engineer review it before use.")):
            rows.append([(x, "note")])
        return SheetFile.Sheet(t("計算書", "Calculation"), [38, 30, 11, 66], rows, 0, False, ["A1:D1"])


class Tool_CalcPlankWall:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "plank_wall.png"), "MenuText": "板柵土留めの計算",
                "ToolTip": "杭と横板で土を支える板柵土留めを計算します。高さ・土・荷重から、杭の太さ、板の厚さ、根入れを決めて立体にし、数量表と計算書を Excel に出します"}

    def Activated(self):
        dlg = PlankWallDialog(FreeCADGui.getMainWindow())
        if not dlg.run() or dlg.answer is None:
            return
        v, post, _b, _r = dlg.answer
        Kit.create(t("板柵土留めの計算", "Plank Retaining Wall Design"), "PlankWall", lambda step: Road.finish(build(v, post, step), v["scale"]), checked=True)


FreeCADGui.addCommand("Construction_CalcPlankWall", Tool_CalcPlankWall())

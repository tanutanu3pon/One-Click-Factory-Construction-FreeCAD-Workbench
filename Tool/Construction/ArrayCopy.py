# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/ArrayCopy.py
"""選んだ物を、格子状・同心円状・線に沿って並べて複写する"""
import math

import FreeCAD
import FreeCADGui
import Part

import Core.ArrayPlan as ArrayPlan
import Core.MakeKit as Kit
from Core.MakeKit import t, vec
from Core.PointStage import PointStage
from Core.QtCompat import QtCore, QtWidgets
from Core.Undo import undo_step
from Tool.Convert.ExportJWW import collect_shapes
from Tool.Convert.ExportVR import _place_of

GRID, POLAR, PATH = range(3)
MANY = 3000


def straight(edge):
    ends = [v.Point for v in edge.Vertexes]
    return len(ends) == 2 and abs((ends[0] - ends[1]).Length - edge.Length) < 1e-7 * max(edge.Length, 1e-9)


class Item:
    """複写する物1つ。box は画面全体の座標"""
    def __init__(self, obj):
        self.obj, self.mesh = obj, getattr(obj, "Mesh", None) is not None
        self.place = _place_of(obj)
        shape = (obj.Mesh if self.mesh else obj.Shape).copy()
        shape.Placement = self.place
        self.box = shape.BoundBox
        self.runs = []                               # 下絵のための線
        edges = [] if self.mesh else shape.Edges
        if edges and len(edges) <= 300:
            for e in edges:
                row = [(p.x, p.y) for p in e.discretize(Number=2 if straight(e) else 24)]
                if max(math.dist(row[0], p) for p in row) > 1e-6:
                    self.runs.append(row)
        else:
            b = self.box
            self.runs = [[(b.XMin, b.YMin), (b.XMax, b.YMin), (b.XMax, b.YMax), (b.XMin, b.YMax), (b.XMin, b.YMin)]]
        self.line = not self.mesh and bool(edges) and not shape.Faces


class Chosen:
    """選んだ物を、複写する物・線・中心の点に分ける"""
    def __init__(self):
        self.items, self.center = [], None
        rest = []
        for sel in FreeCADGui.Selection.getSelectionEx():
            names = [n for n in (sel.SubElementNames or ()) if n]
            points = [n for n in names if n.split(".")[-1].startswith("Vertex")]
            if names and len(points) == len(names):  # 点だけを選んだ物は、中心の目印とみなす
                sub = list(getattr(sel, "SubObjects", ()) or ())
                if sub:
                    p = sub[0].Point
                    self.center = (p.x, p.y)
                rest.append(sel.Object)
            else:
                self.items.append(sel.Object)
        objects = self.items or rest
        self.items = [Item(o) for o in collect_shapes(objects)]

    def lines(self):
        return [n for n, i in enumerate(self.items) if i.line]


class ArrayDialog(Kit.KitDialog):
    PICTURE = (460, 420)

    def __init__(self, chosen, parent=None):
        self.chosen, self.pick, self.plans, self.ways = chosen, False, [], {}
        super(ArrayDialog, self).__init__(t("並べて複写する（配列）", "Array Copy"), parent)
        self.number = chosen.lines()
        b = self._bounds(chosen.items)
        w, h = max(b[3] - b[0], 1.0), max(b[4] - b[1], 1.0)
        tall, big = max(b[5] - b[2], 0.0), max(w, h)
        mid = ((b[0] + b[3]) / 2, (b[1] + b[4]) / 2)
        far = 1e7
        self.combo_mode = self.combo(t("並べ方:", "Arrangement:"), [t("格子状", "Grid"), t("同心円状", "Concentric circles"), t("線や曲線に沿って", "Along a line or curve")], PATH if self.number and len(chosen.items) > 1 else GRID)
        # 格子状
        self.spin_cols = self.whole(t("横の数:", "Columns:"), 4, 1, 1000)
        self.spin_rows = self.whole(t("縦の数:", "Rows:"), 3, 1, 1000)
        self.spin_levels = self.whole(t("高さ方向の段数:", "Levels:"), 1, 1, 500)
        self.combo_space = self.combo(t("間かくの決め方:", "Spacing is:"), [t("中心から中心まで", "Center to center"), t("物と物のすき間", "Gap between items")])
        self.spin_dx = self.spin(t("横の間かく:", "Column spacing:"), round(1.5 * w, 1), -far, far, 10, decimals=2)
        self.spin_dy = self.spin(t("縦の間かく:", "Row spacing:"), round(1.5 * h, 1), -far, far, 10, decimals=2)
        self.spin_dz = self.spin(t("段の間かく:", "Level spacing:"), round(max(1.5 * tall, 1.0), 1), -far, far, 10, decimals=2)
        self.spin_angle = self.spin(t("全体の傾き:", "Angle of the grid:"), 0, -360, 360, 5, "°")
        self.chk_stagger = self.check(t("1段おきに半分ずらす（千鳥）", "Shift every other row by half"))
        # 同心円状
        self.spin_count = self.whole(t("1周の個数:", "Items in a circle:"), 8, 1, 2000)
        self.spin_fill = self.spin(t("並べる角度:", "Angle to fill:"), 360, -360, 360, 15, "°")
        self.spin_rings = self.whole(t("輪の数:", "Number of rings:"), 1, 1, 200)
        self.spin_ring = self.spin(t("輪と輪の間かく:", "Ring spacing:"), round(1.5 * big, 1), 0.01, far, 10, decimals=2)
        self.chk_more = self.check(t("外の輪ほど、数を増やす", "More items in the outer rings"), True)
        self.chk_turn = self.check(t("中心に向けて、物も回す", "Rotate items around the center"), True)
        center = chosen.center or (mid[0] - 2.5 * big, mid[1])
        self.spin_cx = self.spin(t("中心 X:", "Center X:"), center[0], -far, far, 10, decimals=3)
        self.spin_cy = self.spin(t("中心 Y:", "Center Y:"), center[1], -far, far, 10, decimals=3)
        self.btn_center = self.button(t("画面で中心をクリックして決める", "Pick the center on the screen"), self._pick)
        # 線に沿って
        self.combo_path = self.combo(t("沿わせる線:", "Path:"), [chosen.items[n].obj.Label for n in self.number] or [t("（線が選ばれていません）", "(no line selected)")], max(len(self.number) - 1, 0))
        self.combo_way = self.combo(t("並べる数:", "Number of items:"), [t("個数を決めて、等しく分ける", "Divide into equal parts"), t("間かくを決めて、始まりから置く", "Place at a fixed spacing")])
        self.spin_many = self.whole(t("個数:", "Count:"), 10, 1, 3000)
        self.spin_pitch = self.spin(t("間かく:", "Spacing:"), round(1.5 * big, 1), 0.01, far, 10, decimals=2)
        self.spin_start = self.spin(t("始まりをずらす:", "Offset from the start:"), 0, 0, far, 10, decimals=2)
        self.chk_align = self.check(t("線の向きに合わせて回す", "Rotate items to follow the path"), True)
        self.spin_extra = self.spin(t("さらに回す角度:", "Extra rotation:"), 0, -360, 360, 15, "°")
        # 共通
        self.chk_join = self.check(t("複写した物を、1つにまとめる（数が多いと軽くなる）", "Combine the copies into one object (lighter)"))
        self.chk_hide = self.check(t("元の物を隠す", "Hide the original"))
        self.groups = {GRID: (self.spin_cols, self.spin_rows, self.spin_levels, self.combo_space, self.spin_dx, self.spin_dy, self.spin_dz, self.spin_angle, self.chk_stagger),
                       POLAR: (self.spin_count, self.spin_fill, self.spin_rings, self.spin_ring, self.chk_more, self.chk_turn, self.spin_cx, self.spin_cy, self.btn_center),
                       PATH: (self.combo_path, self.combo_way, self.spin_many, self.spin_pitch, self.spin_start, self.chk_align, self.spin_extra, self.chk_hide)}
        self.start()

    @staticmethod
    def _bounds(items):
        boxes = [i.box for i in items]
        return (min(b.XMin for b in boxes), min(b.YMin for b in boxes), min(b.ZMin for b in boxes), max(b.XMax for b in boxes), max(b.YMax for b in boxes), max(b.ZMax for b in boxes))

    def _pick(self):
        self.pick = True
        self.reject()

    def things(self):
        """複写する物。線に沿うときは、沿わせる線を除く"""
        skip = self.number[self.combo_path.currentIndex()] if self.combo_mode.currentIndex() == PATH and self.number else None
        return [i for n, i in enumerate(self.chosen.items) if n != skip]

    def base(self, items):
        b = self._bounds(items)
        return (b[0] + b[3]) / 2, (b[1] + b[4]) / 2, b[2]

    def calculate(self):
        """(複写する位置の一覧, 作れない理由)。元の位置にある物は含めない"""
        mode, items = self.combo_mode.currentIndex(), self.things()
        if not items:
            return [], t("並べる物が選ばれていません。並べる物と線を、Ctrlキーを押しながら選んでください。", "No item to copy is selected. Hold Ctrl and select the item and the line.")
        b = self._bounds(items)
        base = self.base(items)
        if mode == GRID:
            cols, rows, levels = self.spin_cols.value(), self.spin_rows.value(), self.spin_levels.value()
            if cols * rows * levels > 2 * MANY:
                return [], self._many(cols * rows * levels)
            d = [self.spin_dx.value(), self.spin_dy.value(), self.spin_dz.value()]
            if self.combo_space.currentIndex() == 1:
                d = [x + math.copysign(b[k + 3] - b[k], x) for k, x in enumerate(d)]
            if any(n > 1 and abs(x) < 1e-6 for n, x in zip((cols, rows, levels), d)):
                return [], t("間かくが 0 なので、全部重なります。", "The spacing is 0, so the copies would overlap.")
            return ArrayPlan.grid(cols, rows, levels, *d, self.spin_angle.value(), self.chk_stagger.isChecked())[1:], ""
        if mode == POLAR:
            center = (self.spin_cx.value(), self.spin_cy.value())
            r, rings, count = math.dist(base[:2], center), self.spin_rings.value(), self.spin_count.value()
            if r < 1e-6 and (rings > 1 or not self.chk_turn.isChecked()):
                return [], t("中心が、物のまん中と同じ所にあります。中心を離してください。", "The center is at the middle of the item. Move the center away.")
            if abs(self.spin_fill.value()) < 1e-6 and count > 1:
                return [], t("並べる角度が 0 です。", "The angle to fill is 0.")
            total = sum(count * (1 + k * self.spin_ring.value() / r if self.chk_more.isChecked() and r > 1e-6 else 1) for k in range(rings))
            if total > 2 * MANY:
                return [], self._many(total)
            return ArrayPlan.polar(base, center, count, self.spin_fill.value(), rings, self.spin_ring.value(), self.chk_more.isChecked(), self.chk_turn.isChecked())[1:], ""
        if not self.number:
            return [], t("沿わせる線がありません。並べる物と線を、Ctrlキーを押しながら選んでから、もう一度押してください。", "There is no path. Hold Ctrl, select the item and the line, then run this tool again.")
        number = self.number[self.combo_path.currentIndex()]
        if number not in self.ways:
            item = self.chosen.items[number]
            shape = item.obj.Shape.copy()
            shape.Placement = item.place
            self.ways[number] = ArrayPlan.paths(shape.Edges)
        out, by_count = [], self.combo_way.currentIndex() == 0
        for path in self.ways[number]:
            if not path.closed and self.spin_start.value() > path.size:
                continue
            if not by_count and path.size / self.spin_pitch.value() > 2 * MANY:
                return [], self._many(path.size / self.spin_pitch.value())
            out += ArrayPlan.along(path, base, by_count, self.spin_many.value(), self.spin_pitch.value(), self.spin_start.value(), self.chk_align.isChecked(), self.spin_extra.value())
        return out, "" if out else t("始まりをずらす長さが、線より長くなっています。", "The offset is longer than the path.")

    @staticmethod
    def _many(total):
        return t(f"数が多すぎます（約 {total:,.0f} 個）。", f"Too many items (about {total:,.0f}).")

    def status(self):
        mode = self.combo_mode.currentIndex()
        on = {GRID: {}, POLAR: {self.spin_ring: self.spin_rings.value() > 1, self.chk_more: self.spin_rings.value() > 1},
              PATH: {self.spin_many: self.combo_way.currentIndex() == 0, self.spin_pitch: self.combo_way.currentIndex() == 1}}
        for key, boxes in self.groups.items():
            for box in boxes:
                show = key == mode and on[key].get(box, True)
                box.setEnabled(show)
                box.setVisible(show)
                label = self.form.labelForField(box)
                if label is not None:
                    label.setVisible(show)
        self.plans, bad = self.calculate()
        items = self.things()
        total = len(self.plans) * len(items)
        if not bad and total > MANY:
            bad = self._many(total)
        if bad:
            self.plans = []
            return [], [bad], False
        lines = []
        if mode == PATH:
            lines.append("<b>" + t(f"{len(self.plans):,} 個を線の上に置きます", f"{len(self.plans):,} items along the path") + "</b>")
            way = self.ways[self.number[self.combo_path.currentIndex()]]
            lines.append(t(f"線の長さ: {sum(p.size for p in way):,.1f} mm", f"Path length: {sum(p.size for p in way):,.1f} mm"))
            if self.combo_way.currentIndex() == 0 and len(way) == 1 and self.spin_many.value() > 1:
                step = way[0].size / self.spin_many.value() if way[0].closed else (way[0].size - self.spin_start.value()) / (self.spin_many.value() - 1)
                lines.append(t(f"1つの間かく: {step:,.2f} mm", f"Spacing: {step:,.2f} mm"))
        else:
            lines.append("<b>" + t(f"元の物を入れて {len(self.plans) + 1:,} 個（複写は {len(self.plans):,} 個）", f"{len(self.plans) + 1:,} items including the original ({len(self.plans):,} copies)") + "</b>")
            if mode == POLAR:
                lines.append(t(f"いちばん内側の半径: {math.dist(self.base(items)[:2], (self.spin_cx.value(), self.spin_cy.value())):,.2f} mm", f"Innermost radius: {math.dist(self.base(items)[:2], (self.spin_cx.value(), self.spin_cy.value())):,.2f} mm"))
        if not self.plans:
            return lines, [t("複写する物がありません。数を増やしてください。", "There is nothing to copy. Increase the number.")], False
        return lines, [], True

    def paint(self, painter, width, height):
        items = self.things()
        if not items:
            return
        base, b = self.base(items), self._bounds(items)
        runs = [r for i in items for r in i.runs]
        if len(runs) * (len(self.plans) + 1) > 2500:
            runs = [[(b[0], b[1]), (b[3], b[1]), (b[3], b[4]), (b[0], b[4]), (b[0], b[1])]]
        corners = [(b[0], b[1]), (b[3], b[1]), (b[3], b[4]), (b[0], b[4])]

        def _go(p, plan):
            a = math.radians(plan[3])
            x, y = p[0] - base[0], p[1] - base[1]
            return base[0] + plan[0] + x * math.cos(a) - y * math.sin(a), base[1] + plan[1] + x * math.sin(a) + y * math.cos(a)
        spots = corners + [_go(p, q) for q in self.plans for p in corners]
        mode = self.combo_mode.currentIndex()
        way = []
        if mode == PATH and self.number:
            way = self.chosen.items[self.number[self.combo_path.currentIndex()]].runs
            spots += [p for r in way for p in r]
        elif mode == POLAR:
            spots.append((self.spin_cx.value(), self.spin_cy.value()))
        place, k = Kit.fit(spots, width, height)
        for r in way:
            Kit.polyline(painter, place, r, (230, 120, 20), 2)
        if mode == POLAR:
            x, y, s = self.spin_cx.value(), self.spin_cy.value(), 6 / k
            Kit.polyline(painter, place, [(x - s, y), (x + s, y)], (215, 30, 40), 2)
            Kit.polyline(painter, place, [(x, y - s), (x, y + s)], (215, 30, 40), 2)
        for q in self.plans:
            for r in runs:
                Kit.polyline(painter, place, [_go(p, q) for p in r], (30, 110, 215))
        for r in runs:
            Kit.polyline(painter, place, r, (40, 45, 55) if mode != PATH else (170, 175, 185), 2)


def name_for(old, name):
    """写しの名前。吹き出しの部品は、あとでミラーしても文字と分かるように、元の名前を引き継ぐ"""
    return old.Name.rstrip("0123456789") if old.Name.startswith("Callout_") else name


def dress(new, old):
    """色と線の太さを、元の物に合わせる"""
    a, b = getattr(new, "ViewObject", None), getattr(old, "ViewObject", None)
    if a is None or b is None:
        return
    # 面ごとの色（ShapeAppearance）は、全体の色のあとに写す
    for name in ["ShapeColor", "ShapeAppearance", "LineColor", "PointColor", "LineWidth", "PointSize", "Transparency", "DisplayMode"]:
        if not hasattr(b, name):
            continue
        try:
            setattr(a, name, getattr(b, name))
        except Exception:                            # 持っていない項目は、初めの値のまま
            pass


def put(doc, items, plans, base, join):
    """複写した物を書類に入れる"""
    group = doc.addObject("App::DocumentObjectGroup", "ArrayCopy")
    group.Label = t(f"配列 {len(plans)}個", f"Array of {len(plans)}")
    spin = vec(0, 0, 1)
    moves = []
    for x, y, z, a in plans:
        turn = FreeCAD.Placement(vec(0, 0, 0), FreeCAD.Rotation(spin, a), vec(*base))
        moves.append(FreeCAD.Placement(vec(x, y, z), FreeCAD.Rotation()).multiply(turn))
    made = []
    for item in items:
        old = item.obj
        kind, key = ("Mesh::Feature", "Mesh") if item.mesh else ("Part::Feature", "Shape")
        if join:
            obj = doc.addObject(kind, name_for(old, "ArrayItem"))
            if item.mesh:
                whole = None
                for m in moves:
                    one = old.Mesh.copy()
                    one.Placement = FreeCAD.Placement()                 # まとめるときは置き場所が無視されるので、点そのものを動かす
                    one.transform(m.multiply(item.place).toMatrix())
                    if whole is None:
                        whole = one
                    else:
                        whole.addMesh(one)
                obj.Mesh = whole
            else:
                parts = []
                for m in moves:
                    one = old.Shape.copy()
                    one.Placement = m.multiply(item.place)
                    parts.append(one)
                obj.Shape = Part.makeCompound(parts)
            obj.Label = old.Label + t("（配列）", " (array)")
            dress(obj, old)
            group.addObject(obj)
            made.append(obj)
            continue
        for n, m in enumerate(moves, 1):
            obj = doc.addObject(kind, name_for(old, "ArrayItem"))
            setattr(obj, key, getattr(old, key).copy())
            obj.Placement = m.multiply(item.place)
            obj.Label = f"{old.Label} ({n})"
            dress(obj, old)
            group.addObject(obj)
            made.append(obj)
    return made


class Tool_ArrayCopy:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "draft_array.png"), "MenuText": "並べて複写する（配列）",
                "ToolTip": "選んだ物を、格子状、同心円状、または選んだ直線や曲線に沿って並べて複写します。立体も線も使えます（AutoCADの配列複写 ARRAY）"}

    def Activated(self):
        doc = FreeCAD.ActiveDocument
        chosen = Chosen() if doc and FreeCADGui.Selection.getSelection() else None
        if chosen is None or not chosen.items:
            QtWidgets.QMessageBox.information(None, t("並べる物を選んでください", "Select an item"), t(
                "並べたい物を選んでから、もう一度押してください。\n線や曲線に沿って並べるときは、並べる物と線を、Ctrlキーを押しながら選びます。",
                "Select the item to copy, then run this tool again.\nTo place copies along a line or curve, hold Ctrl and select both the item and the line."))
            return
        self.ask(doc, ArrayDialog(chosen, FreeCADGui.getMainWindow()))

    def ask(self, doc, dlg):
        if dlg.run():
            self.make(doc, dlg)
        elif dlg.pick:                               # 画面で中心を選んでから、同じ画面に戻る
            dlg.pick = False

            def _done(points):
                dlg.spin_cx.setValue(points[0][0])
                dlg.spin_cy.setValue(points[0][1])
                QtCore.QTimer.singleShot(50, lambda: self.ask(doc, dlg))
                return False
            PointStage(t("並べる中心を選ぶ", "Pick the Center"), [t("円の中心にする点をクリック", "Click the center point")], 1, _done, lambda points: []).start()

    @staticmethod
    def make(doc, dlg):
        items = dlg.things()
        try:
            with undo_step(doc, "Array copy"):
                made = put(doc, items, dlg.plans, dlg.base(items), dlg.chk_join.isChecked())
                if dlg.combo_mode.currentIndex() == PATH and dlg.chk_hide.isChecked():
                    for item in items:
                        item.obj.ViewObject.Visibility = False
                doc.recompute()
        except Exception as e:
            FreeCAD.Console.PrintError(f"ArrayCopy: {e}\n")
            QtWidgets.QMessageBox.critical(None, t("エラー", "Error"), t(f"作成できませんでした。\n{e}", f"Could not create it.\n{e}"))
            return
        FreeCADGui.Selection.clearSelection()
        if len(made) <= 200:
            for obj in made:
                FreeCADGui.Selection.addSelection(obj)


FreeCADGui.addCommand("Construction_ArrayCopy", Tool_ArrayCopy())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/TextStamp/HollowText.py
"""文字のくり抜き。選んだ平らな面の輪郭から、壁の厚みだけ内側を、決めた深さまで掘る。文字でなくても使える"""
import math

import FreeCAD
import FreeCADGui
import Part

import Core.LineWork as LineWork
import Core.MakeKit as Kit
import Core.OffsetPath as OffsetPath
from Core.MakeKit import t, vec
from Core.QtCompat import QtWidgets
from Core.SignArt import area
from Core.TextShape import face_of
from Core.Undo import undo_step


def within(loop, p):
    """点が、輪郭の中にあるか"""
    hit = False
    for (ax, ay), (bx, by) in zip(loop, loop[1:] + loop[:1]):
        if (ay > p[1]) != (by > p[1]) and p[0] < ax + (p[1] - ay) * (bx - ax) / (by - ay):
            hit = not hit
    return hit


def split(loops):
    """交わらない輪郭の集まりを [(外側, [穴, ...]), ...] に分ける。輪郭の向きは問わない"""
    homes = [[j for j, b in enumerate(loops) if j != i and within(b, a[0])] for i, a in enumerate(loops)]                                          # その輪郭を囲む輪郭
    out = {i: (loops[i], []) for i, h in enumerate(homes) if len(h) % 2 == 0}
    for i, h in enumerate(homes):
        if len(h) % 2:
            out[max(h, key=lambda j: len(homes[j]))][1].append(loops[i])
    return list(out.values())


class Region(OffsetPath.Path):
    """外側の輪郭と穴を、まとめて1つの線の集まりとして扱う。中身が、いつも進む向きの左になるように並べる"""

    def __init__(self, loops):
        self.closed, self.segments, self.rings = True, [], []
        for outer, holes in split(loops):
            for ring, way in [(outer, 1)] + [(h, -1) for h in holes]:
                ring = ring if (area(ring) > 0) == (way > 0) else ring[::-1]
                one = OffsetPath.Path([("line", tuple(a) + tuple(b), False) for a, b in zip(ring, ring[1:] + ring[:1]) if math.dist(a, b) > 1e-7], True)
                start = len(self.segments)
                self.segments += one.segments
                self.rings.append((start, len(one.segments)))
        self._prepare()

    def corners(self):
        return [(start + i, start + (i + 1) % n) for start, n in self.rings for i in range(n)]


def inside(loops, wall):
    """輪郭から wall だけ内側の部分: [(外側の点の並び, [穴の点の並び, ...]), ...]。細すぎて何も残らなければ空"""
    rings = []
    for chain, closed in OffsetPath.offset(Region(loops), wall, corner="round"):
        points = []
        for kind, v, back in chain:
            n = 1 if kind == "line" else max(1, int(math.ceil(v[6] / math.radians(12))))
            end = LineWork.span(kind, v)
            row = [LineWork.spot(kind, v, end * i / n) for i in range(n + 1)]
            points += [tuple(p) for p in (row[::-1] if back else row)][:-1]
        if closed and len(points) > 2 and abs(area(points)) > 0.05 * wall * wall:
            rings.append(points)
    return split(rings) if rings else []


class Spot:
    """掘る面1つ: 持ち主の立体の番号と、面の上の向き（原点・横・縦・外向き）"""

    def __init__(self, shape, number):
        self.face, self.number = shape.Faces[number], number
        self.n = normal(self.face)
        self.o = self.face.Vertexes[0].Point
        solids = shape.Solids
        self.solid = next((i for i, s in enumerate(solids) if any(f.isSame(self.face) for f in s.Faces)), 0)
        owner = solids[self.solid]
        self.thick = max((self.o - p.Point).dot(self.n) for p in owner.Vertexes)     # 面から裏までの厚さ

    def axes(self, like=None):
        """面の上の横と縦の向き。like があれば、同じ向きと原点を使う"""
        if like is not None:
            self.o, self.x, self.y = like.o, like.x, like.y
            return
        side = vec(0, 1, 0) if abs(self.n.y) < 0.9 else vec(0, 0, 1)                # なるべく、y か z を上にする
        if abs(self.n.z) < 0.7:
            side = vec(0, 0, 1)
        self.x = side.cross(self.n)
        self.x.normalize()
        self.y = self.n.cross(self.x)

    def loops(self, fine):
        """輪郭を、面の上の点の並びにする"""
        out = []
        for wire in self.face.Wires:
            points = []
            for edge in wire.OrderedEdges:
                row = edge.discretize(Deflection=fine) if type(edge.Curve).__name__ not in ("Line", "GeomLine") else [v.Point for v in edge.Vertexes]
                row = [((p - self.o).dot(self.x), (p - self.o).dot(self.y)) for p in row]
                if points and math.dist(points[-1], row[0]) > math.dist(points[-1], row[-1]):
                    row.reverse()
                elif not points:                     # 始めの線は、次の線とつながる側を終わりにする
                    self._first(row, wire)
                points += row if not points else row[1:]
            if len(points) > 3 and math.dist(points[0], points[-1]) < 1e-4:
                points.pop()
            out.append(points)
        return out

    def _first(self, row, wire):
        edges = wire.OrderedEdges
        if len(edges) < 2:
            return
        near = [((p.Point - self.o).dot(self.x), (p.Point - self.o).dot(self.y)) for p in edges[1].Vertexes]
        if min(math.dist(row[0], q) for q in near) < min(math.dist(row[-1], q) for q in near):
            row.reverse()

    def lift(self, shape, high):
        """平らな所（z = 0 が面）で作った形を、この面の上へ移す。high だけ外へずらす"""
        m = FreeCAD.Matrix(self.x.x, self.y.x, self.n.x, self.o.x + self.n.x * high, self.x.y, self.y.y, self.n.y, self.o.y + self.n.y * high, self.x.z, self.y.z, self.n.z, self.o.z + self.n.z * high, 0, 0, 0, 1)
        made = shape.copy()
        made.Placement = FreeCAD.Placement(m).multiply(made.Placement)
        return made


def flat(face):
    """平らな面か。大きさを変えた文字の面は、平らでも、曲面の種類になっているので、形で見分ける"""
    if type(face.Surface).__name__ in ("Plane", "GeomPlane"):
        return True
    try:
        return face.findPlane(1e-4) is not None
    except Exception:
        return False


def normal(face):
    """面のまん中での、外向き"""
    u0, u1, v0, v1 = face.ParameterRange
    way = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2)
    way.normalize()
    return way


def alike(shape, spot):
    """spot と同じ向き・同じ高さの、平らな面の番号"""
    out = []
    for i, face in enumerate(shape.Faces):
        if flat(face):
            if normal(face).dot(spot.n) > 0.9999 and abs((face.Vertexes[0].Point - spot.o).dot(spot.n)) < 1e-3:
                out.append(i)
    return out


def chosen():
    """選んだ物と面: [(物, [面の番号, ...]), ...]。物だけを選んだときは、いちばん高い所の上向きの面"""
    out = []
    for sel in FreeCADGui.Selection.getSelectionEx() if FreeCAD.ActiveDocument else []:
        shape = getattr(sel.Object, "Shape", None)
        if shape is None or shape.isNull() or not shape.Solids:
            continue
        faces = [int(n[4:]) - 1 for n in sel.SubElementNames if n.startswith("Face")]
        faces = [i for i in faces if flat(shape.Faces[i])]
        if not faces and not sel.SubElementNames:
            tops = [(f.Vertexes[0].Point.z, i) for i, f in enumerate(shape.Faces) if flat(f) and normal(f).z > 0.999]
            faces = [max(tops)[1]] if tops else []
        if faces:
            out.append((sel.Object, faces))
    return out


class Job:
    """掘る面の集まり。壁の厚みごとに、計算した輪郭を覚えておく"""

    def __init__(self, obj, faces):
        self.obj, self.shape = obj, obj.Shape
        self.picked = [Spot(self.shape, i) for i in faces]
        self.every = []
        for spot in self.picked:
            spot.axes()
            for i in alike(self.shape, spot):
                if i not in [s.number for s in self.every]:
                    more = Spot(self.shape, i)
                    more.axes(spot)
                    self.every.append(more)
        self.found, self.lines = {}, {}

    def spots(self, all_):
        return self.every if all_ else self.picked

    def loops(self, spot):
        if spot.number not in self.lines:
            self.lines[spot.number] = spot.loops(0.02)
        return self.lines[spot.number]

    def rooms(self, spot, wall):
        key = (spot.number, round(wall, 3))
        if key not in self.found:
            try:
                self.found[key] = inside(self.loops(spot), wall)
            except Exception as e:                   # 輪郭が読めない面は、掘らない
                FreeCAD.Console.PrintLog(f"HollowText: {e}\n")
                self.found[key] = []
        return self.found[key]

    def made(self, wall, depth, all_):
        """(できた形, 掘った体積)"""
        solids, gone = list(self.shape.Solids), 0.0
        for n, solid in enumerate(solids):
            tools = []
            for spot in self.spots(all_):
                if spot.solid != n:
                    continue
                deep = depth if depth < spot.thick - 0.01 else spot.thick + 1.0                              # 裏まで届くときは、つきぬける
                for outer, holes in self.rooms(spot, wall):
                    tools.append(spot.lift(face_of(outer, holes).extrude(vec(0, 0, deep + 1.0)), -deep))
            if tools:
                was = solid.Volume
                solids[n] = Kit.carve(solid, tools)
                gone += was - solids[n].Volume
        return solids[0] if len(solids) == 1 else Part.makeCompound(solids), gone


class HollowDialog(Kit.KitDialog):
    PICTURE = (460, 300)

    def __init__(self, jobs, parent=None):
        super(HollowDialog, self).__init__(t("文字のくり抜き", "Hollow Out Text"), parent)
        self.jobs = jobs
        thick = min(s.thick for j in jobs for s in j.picked)
        size = min(math.sqrt(s.face.Area) for j in jobs for s in j.picked)
        self.spin_depth = self.spin(t("くり抜く深さ:", "Depth:"), round(max(0.2, 0.7 * thick), 1), 0.1, max(thick + 1, 1.0), 0.5, decimals=2)
        self.spin_wall = self.spin(t("残す壁の厚み:", "Wall thickness:"), round(max(0.4, min(1.2, 0.06 * size)), 1), 0.1, 100, 0.1, decimals=2)
        self.chk_all = self.check(t("同じ高さの面（ほかの文字）も、全部くり抜く", "Hollow every face at the same level (the other letters too)"), True)
        self.start()

    def values(self):
        return {"depth": self.spin_depth.value(), "wall": self.spin_wall.value(), "all": self.chk_all.isChecked()}

    def status(self):
        v = self.values()
        spots = [(j, s) for j in self.jobs for s in j.spots(v["all"])]
        rooms = [j.rooms(s, v["wall"]) for j, s in spots]
        empty = sum(not r for r in rooms)
        thick = min(s.thick for _j, s in spots)
        gone = sum(abs(area(a)) - sum(abs(area(h)) for h in holes) for r in rooms for a, holes in r) * min(v["depth"], thick)
        lines = ["<b>" + t(f"面 {len(spots)} つを、深さ {v['depth']:g} mm、壁 {v['wall']:g} mm でくり抜きます", f"{len(spots)} faces, {v['depth']:g} mm deep with {v['wall']:g} mm walls") + "</b>"]
        if v["depth"] >= thick - 0.01:
            lines.append(t("裏までつきぬけます（底は残りません）。", "It goes right through (no bottom is left)."))
        else:
            lines.append(t(f"底に残る厚み {thick - v['depth']:.2f} mm（全体の厚さ {thick:.2f} mm）", f"{thick - v['depth']:.2f} mm is left at the bottom (total {thick:.2f} mm)"))
        lines.append(t(f"減る体積 約 {gone / 1000:.3g} cm³", f"Removes about {gone / 1000:.3g} cm³"))
        notes = []
        if empty:
            notes.append(t(f"細くて、くり抜けない面が {empty} つあります。壁を薄くすると、くり抜けます。", f"{empty} faces are too thin to hollow. Use a thinner wall."))
        if v["wall"] < 0.8 or 0 < thick - v["depth"] < 0.8:
            notes.append(t("3Dプリントするときは、壁も底も 0.8 mm 以上がおすすめです。", "For 3D printing, 0.8 mm or more is recommended for walls and bottom."))
        return lines, notes, empty < len(spots)

    def paint(self, painter, width, height):
        v = self.values()
        job = self.jobs[0]
        spots = [s for s in job.spots(v["all"]) if s.x == job.picked[0].x and s.o == job.picked[0].o]
        points = [p for s in spots for loop in job.loops(s) for p in loop]
        place, _k = Kit.fit(points, width, height)
        for s in spots:
            for outer, holes in split(job.loops(s)):
                Kit.polygon(painter, place, outer, (90, 150, 215))
                for h in holes:
                    Kit.polygon(painter, place, h, (255, 255, 255))
            for outer, holes in job.rooms(s, v["wall"]):
                Kit.polygon(painter, place, outer, (222, 232, 244))
                for h in holes:
                    Kit.polygon(painter, place, h, (90, 150, 215))
            for _outer, holes in split(job.loops(s)):
                for h in holes:
                    Kit.polygon(painter, place, h, (255, 255, 255))


def apply(jobs, v):
    """くり抜いた形を新しい物として置き、元の物は隠す"""
    doc = FreeCAD.ActiveDocument
    out = []
    with undo_step(doc, "HollowText"):
        for job in jobs:
            shape, gone = job.made(v["wall"], v["depth"], v["all"])
            Kit.check_shape(shape, job.obj.Label)
            obj = doc.addObject("Part::Feature", "HollowText")
            obj.Label = job.obj.Label + t("（くり抜き）", " (hollow)")
            obj.Shape = shape
            obj.addProperty("App::PropertyFloat", "Removed_mm3", "HollowText", "")
            obj.Removed_mm3 = gone
            home = job.obj.getParentGeoFeatureGroup() if hasattr(job.obj, "getParentGeoFeatureGroup") else None
            if home is not None:
                home.addObject(obj)
            view, old = getattr(obj, "ViewObject", None), getattr(job.obj, "ViewObject", None)
            if view is not None and old is not None:
                view.ShapeColor = old.ShapeColor
                old.Visibility = False
            out.append(obj)
        doc.recompute()
    return out


class Tool_HollowText:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "text_hollow.png"), "MenuText": "文字のくり抜き",
                "ToolTip": "作った文字の面をクリックしてから押すと、ふちの壁を残して、文字の中をくり抜きます。深さと壁の厚みを調整できます。光る看板の箱文字や、樹脂を流し込む文字に使えます"}

    def Activated(self):
        title = t("文字のくり抜き", "Hollow Out Text")
        picked = chosen()
        if not picked:
            QtWidgets.QMessageBox.information(FreeCADGui.getMainWindow(), title, t("先に「3D文字・銘板作成」などで立体の文字を作り、文字の平らな面をクリックして選んでから、もう一度押してください。", "Make solid text first (for example with 3D Text), click a flat face of it, then press this button again."))
            return
        try:
            jobs = [Job(obj, faces) for obj, faces in picked]
            dlg = HollowDialog(jobs, FreeCADGui.getMainWindow())
            if dlg.run():
                apply(jobs, dlg.values())
        except Exception as e:
            FreeCAD.Console.PrintError(f"HollowText: {e}\n")
            QtWidgets.QMessageBox.critical(FreeCADGui.getMainWindow(), title, t(f"くり抜けませんでした。\n{e}", f"Could not hollow it out.\n{e}"))


FreeCADGui.addCommand("Ring_HollowText", Tool_HollowText())

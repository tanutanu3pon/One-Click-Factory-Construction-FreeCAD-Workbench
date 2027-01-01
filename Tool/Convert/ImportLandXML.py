# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/ImportLandXML.py
"""LandXML・J-LandXML の面・中心線・横断面・座標点を、図面に読み込む"""
import math
import os

import FreeCAD
import FreeCADGui
import numpy as np
import Part

import Core.LandXmlFile as LandXml
import Core.MakeKit as Kit
import Core.Progress as Progress
import Core.SiteData as Site
from Core.Language import tr as _t
from Core.QtCompat import QtWidgets
from Core.TextShape import Writer
from Core.Undo import undo_step

KINDS = {"ExistingGround": ("現況地形", "Existing ground", (0.60, 0.72, 0.45)), "FinishedGrade": ("計画の面", "Finished grade", (0.55, 0.57, 0.62)),
         "SubBase": ("路床面", "Subbase", (0.72, 0.62, 0.45)), "SubGrade": ("路体面", "Subgrade", (0.66, 0.52, 0.36)), "ExtraFill": ("余盛の面", "Extra fill", (0.76, 0.66, 0.50)),
         "Excavation": ("掘削面", "Excavation", (0.70, 0.45, 0.32)), "SoilLayer": ("地層の境目", "Soil layer", (0.80, 0.70, 0.40))}
PLAIN = ((0.60, 0.72, 0.45), (0.55, 0.62, 0.74), (0.80, 0.66, 0.48), (0.68, 0.58, 0.74))
TITLE = ("LandXMLを読み込む", "Import LandXML")


def ask_file():
    path, _ = QtWidgets.QFileDialog.getOpenFileName(FreeCADGui.getMainWindow(), _t("LandXMLのファイルを選ぶ", "Choose a LandXML file"), "", "LandXML (*.xml *.XML *.landxml);;All Files (*)")
    if not path:
        return None
    try:
        with Progress.ProgressManager() as bar:
            bar.start(title=_t(*TITLE), initial_text=_t("ファイルを読んでいます...", "Reading the file..."))
            data = LandXml.read(path, lambda n: bar.update(int(n)))
        return data, os.path.splitext(os.path.basename(path))[0]
    except LandXml.LandXmlError as e:
        text = (_t("LandXMLのファイルではないようです。", "This does not seem to be a LandXML file.") if e.reason == "not_landxml"
                else _t("読み込める面・中心線・座標点が見つかりませんでした。", "No surfaces, alignments or points were found."))
    except Exception as e:
        FreeCAD.Console.PrintError(f"ImportLandXML: {e}\n")
        text = _t(f"ファイルを読めませんでした。\n{e}", f"The file could not be read.\n{e}")
    QtWidgets.QMessageBox.warning(FreeCADGui.getMainWindow(), _t(*TITLE), text)
    return None


def station_name(line, sta, pitch):
    """測点の名前（No.17+5.2 の形）。pitch = 測点の間隔（m）"""
    d = line.chain(sta)
    number = math.floor(d / pitch + 1e-6)
    rest = d - number * pitch
    return f"No.{number}" + (f"+{rest:.1f}" if rest > 0.05 else "")


def stations(line, pitch):
    """測点の累加距離。ブレーキがあっても、切りのよい測点を選ぶ"""
    edges = [line.start] + [q[0] for q in line.jumps if line.start < q[0] < line.start + line.length] + [line.start + line.length]
    out = []
    for a, b in zip(edges, edges[1:]):
        first = line.chain(a)
        n = math.ceil(first / pitch - 1e-6)
        while a + n * pitch - first <= b + 1e-6:
            out.append(a + n * pitch - first)
            n += 1
    return [s for i, s in enumerate(out) if i == 0 or s - out[i - 1] > 1e-3]


def corners(data):
    """全部の点の、いちばん小さい所と大きい所"""
    clouds = [s.points for s in data.surfaces]
    for line in data.alignments:
        heights = [q[1] for q in line.pvi] + [z for c in line.sections for s in c.shapes for _x, z in s[4]]
        p = np.column_stack([line.xy[:, 1], line.xy[:, 0], np.full(len(line.xy), min(heights) if heights else np.nan)])
        clouds.append(p)
    if data.points:
        clouds.append(np.array([[p[1], p[2], np.nan if p[3] is None else p[3]] for p in data.points], float))
    every = np.vstack(clouds)
    with np.errstate(all="ignore"):
        high = every[:, 2][np.isfinite(every[:, 2])]
    return (every[:, 0].min(), every[:, 1].min(), high.min() if len(high) else 0.0), (every[:, 0].max(), every[:, 1].max(), high.max() if len(high) else 0.0)


def plan_edges(line, origin):
    """平面の中心線（高さ0）。直線と円は、そのままの線と円にする"""
    edges = []
    for kind, points, _way in line.parts:
        v = [FreeCAD.Vector((x - origin[1]) * Site.MM, (y - origin[0]) * Site.MM, 0) for x, y in np.asarray(points).tolist()]
        if kind == "line":
            edges += [Part.makeLine(a, b) for a, b in zip(v, v[1:]) if (b - a).Length > 1e-3]
        elif kind == "arc":
            edges.append(Part.Arc(v[0], v[len(v) // 2], v[-1]).toShape())
        else:
            curve = Part.BSplineCurve()
            curve.interpolate(v[::max(1, len(v) // 40)][:-1] + [v[-1]])
            edges.append(curve.toShape())
    try:
        return Part.Wire(edges)
    except Exception:                                 # 区間の間に、すき間があるとき
        return Part.makeCompound(edges)


def draw(doc, data, title, v, origin, step):
    top = Site.new_group(doc, "LandXML", f"LandXML {title}", origin)
    if v["surfaces"] and data.surfaces:
        group = Site.new_group(doc, "LandXMLSurfaces", _t("面", "Surfaces"), parent=top)
        for i, s in enumerate(data.surfaces):
            kind = KINDS.get(s.kind)
            label = s.name or (_t(*kind[:2]) if kind else f"Surface {i + 1}")
            if kind and s.name:
                label += _t("（", " (") + _t(*kind[:2]) + _t("）", ")")
            if len(s.faces):
                Site.add_mesh(doc, group, "LandXMLSurface", label, s.points, s.faces, origin, kind[2] if kind else PLAIN[i % len(PLAIN)])
            else:
                Site.add_shape(doc, group, "LandXMLPoints", label, Part.makeCompound([Part.Vertex(q) for q in Site.vectors(s.points, origin)]), (0.45, 0.35, 0.25))
            step(20 + 30 * (i + 1) / len(data.surfaces))
    size = v["text"] * Site.MM
    for n, line in enumerate(data.alignments):
        name = line.name or f"Alignment {n + 1}"
        group = Site.new_group(doc, "LandXMLAlignment", name, parent=top)

        def _spots(items):
            return Site.vectors([(*line.spot(s, x), z) for s, x, z in items], origin)
        if v["lines"]:
            Site.add_shape(doc, group, "CenterLine", _t(f"中心線（平面） {name}", f"Center line (plan) {name}"), plan_edges(line, origin), (0.85, 0.10, 0.12), 3)
            for label, height, color in ((_t("中心線（計画の高さ）", "Center line (design height)"), line.height, (0.90, 0.45, 0.05)), (_t("中心線の下の現況", "Existing ground under the center line"), line.ground_height, (0.45, 0.32, 0.18))):
                marks = sorted(set(np.arange(line.start, line.start + line.length, 1.0).tolist() + [line.start + line.length] + [q[0] for q in line.pvi]))
                items = [(s, 0.0, height(s)) for s in marks if line.start <= s <= line.start + line.length + 1e-6 and height(s) is not None]
                p = _spots(items) if len(items) > 1 else []
                p = [q for i, q in enumerate(p) if i == 0 or (q - p[i - 1]).Length > 1e-3]
                if len(p) > 1:
                    Site.add_shape(doc, group, "Profile", label, Part.makePolygon(p), color, 3)
        if v["marks"]:
            pen, ticks, texts = Writer(size), [], []
            for s in stations(line, v["pitch"]):
                a, b = _spots([(s, -0.6 * v["text"], origin[2]), (s, 0.6 * v["text"], origin[2])])
                ticks.append(Part.makeLine(a, b))
                spot = _spots([(s, 1.0 * v["text"], origin[2])])[0]
                texts += pen.write(station_name(line, s, v["pitch"]), spot.x, spot.y - size / 2, 0)
            if ticks:
                Site.add_shape(doc, group, "Stations", _t("測点のしるし", "Station marks"), Part.makeCompound(ticks), (0.15, 0.15, 0.18), 2)
            if texts:
                Site.add_shape(doc, group, "StationNames", _t("測点の名前", "Station names"), Part.makeCompound(texts), (0.15, 0.15, 0.18), 1, True, False)
        if v["sections"] and line.sections:
            for label, color, pieces in ((_t("横断面（設計）", "Cross sections (design)"), (0.10, 0.30, 0.75), [(c.sta, p) for c in line.sections for _n, _d, _s, closed, p in c.shapes if not closed]),
                                         (_t("横断面（現況）", "Cross sections (ground)"), (0.45, 0.32, 0.18), [(c.sta, p) for c in line.sections for p in c.ground])):
                wires = []
                for sta, points in pieces:
                    p = _spots([(sta, x, z) for x, z in points])
                    p = [q for i, q in enumerate(p) if i == 0 or (q - p[i - 1]).Length > 1e-3]
                    if len(p) > 1:
                        wires.append(Part.makePolygon(p))
                if wires:
                    Site.add_shape(doc, group, "CrossSections", label, Part.makeCompound(wires), color, 2)
        if v["skin"] and len(line.sections) > 1:
            made = LandXml.skins(line)
            for i, (label, (points, faces)) in enumerate(made.items()):
                Site.add_mesh(doc, group, "DesignSurface", _t(f"横断面をつないだ面 {label}", f"Surface through the sections: {label}"), points, faces, origin, (0.50, 0.52, 0.57) if i == 0 else PLAIN[i % len(PLAIN)])
        step(50 + 35 * (n + 1) / len(data.alignments))
    if v["points"] and data.points:
        group = Site.new_group(doc, "LandXMLPointGroup", _t("座標点", "Points"), parent=top)
        pen, texts, dots = Writer(size), [], []
        for name, x, y, z in data.points:
            p = Site.vectors([(x, y, origin[2] if z is None else z)], origin)[0]
            dots.append(Part.Vertex(p))
            if len(data.points) <= 1500 and name:
                texts += pen.write(name, p.x + 0.4 * size, p.y + 0.4 * size, p.z)
        Site.add_shape(doc, group, "SurveyPoints", _t(f"{len(dots):,} 点", f"{len(dots):,} points"), Part.makeCompound(dots), (0.86, 0.10, 0.12))
        if texts:
            Site.add_shape(doc, group, "PointNames", _t("点名", "Point names"), Part.makeCompound(texts), (0.15, 0.15, 0.18), 1, True, False)
    return top


class LandXMLDialog(Kit.KitDialog):
    PICTURE = (460, 380)

    def __init__(self, data=None, title="", parent=None):
        super(LandXMLDialog, self).__init__(_t(*TITLE), parent)
        self.data, self.title = data, title
        self.btn_make.setText(_t("読み込む", "Import"))
        low, high = corners(data)
        cuts = any(c.shapes or c.ground for a in data.alignments for c in a.sections)
        joined = any(sum(bool(c.shapes) for c in a.sections) > 1 for a in data.alignments)
        self.boxes = {}
        for key, text, on, able in (("surfaces", _t("面（地形や設計の面）", "Surfaces"), True, bool(data.surfaces)), ("lines", _t("中心線（平面の線と、高さの付いた線）", "Center lines (plan and 3D)"), True, bool(data.alignments)),
                                    ("marks", _t("測点のしるしと名前", "Station marks and names"), True, bool(data.alignments)), ("sections", _t("横断面の線", "Cross section lines"), True, cuts),
                                    ("skin", _t("設計の横断面をつないで、面を作る", "Make a surface through the design sections"), True, joined), ("points", _t("座標点", "Points"), True, bool(data.points))):
            self.boxes[key] = self.check(text, on and able)
            self.boxes[key].setEnabled(able)
        self.spin_pitch = self.spin(_t("測点の間隔:", "Station interval:"), 20, 1, 1000, 1, " m")
        self.spin_text = self.spin(_t("文字の高さ:", "Text height:"), min(20, max(0.5, round(max(high[0] - low[0], high[1] - low[1]) / 150, 1))), 0.05, 100, 0.1, " m", 2)
        self.place = Site.PlaceRow(self)
        self.low, self.high = low, high
        self.start()

    def values(self):
        v = {k: b.isChecked() and b.isEnabled() for k, b in self.boxes.items()}
        v.update(pitch=self.spin_pitch.value(), text=self.spin_text.value())
        return v

    def status(self):
        d, v = self.data, self.values()
        faces, sections = sum(len(s.faces) for s in d.surfaces), sum(len(a.sections) for a in d.alignments)
        lines = [f"<b>{self.title}</b>", _t(f"面 {len(d.surfaces)}（三角形 {faces:,}）・中心線 {len(d.alignments)}・横断面 {sections}・座標点 {len(d.points):,}",
                                            f"{len(d.surfaces)} surfaces ({faces:,} triangles), {len(d.alignments)} alignments, {sections} sections, {len(d.points):,} points")]
        if d.system:
            lines.append(_t("座標系:", "Coordinate system:") + f" {d.system}")
        for a in d.alignments[:3]:
            lines.append(_t(f"{a.name}：延長 {a.length:,.2f} m", f"{a.name}: {a.length:,.2f} m long"))
        notes = self.place.status()
        if "spiral" in d.notes:
            notes.append(_t("緩和曲線の長さと、始点・終点が少し合わない所があります。始点と終点に合わせて描きます。", "Some transition curves do not match their end points exactly. They are fitted to the end points."))
        if "geometry" in d.notes:
            notes.append(_t("読めない形の区間があり、飛ばしました。", "Some segments could not be read and were skipped."))
        if any(not len(s.faces) for s in d.surfaces):
            notes.append(_t("三角形のない面は、点だけを置きます。", "Surfaces without triangles are imported as points only."))
        good = any(v[k] for k in self.boxes)
        return lines, notes if good else notes + [_t("読み込む物を選んでください。", "Choose something to import.")], good

    def paint(self, painter, width, height):
        d, v = self.data, self.values()
        place, k = Kit.fit([(self.low[1], self.low[0]), (self.high[1], self.high[0])], width, height)
        if v["surfaces"]:
            for i, s in enumerate(d.surfaces):
                kind = KINDS.get(s.kind)
                color = tuple(int(255 * c) for c in (kind[2] if kind else PLAIN[i % len(PLAIN)]))
                for f in s.faces[::max(1, len(s.faces) // 9000)].tolist():
                    Kit.polygon(painter, place, [(s.points[q][1], s.points[q][0]) for q in f], color, tuple(int(0.85 * c) for c in color))
        for a in d.alignments:
            if v["sections"] or v["skin"]:
                for c in a.sections:
                    far = [x for s in c.shapes for x, _z in s[4]] + [x for g in c.ground for x, _z in g]
                    if far:
                        Kit.polyline(painter, place, [a.spot(c.sta, x)[::-1] for x in (min(far), max(far))], (60, 100, 200))
            if v["lines"] or v["marks"]:
                Kit.polyline(painter, place, a.xy[::max(1, len(a.xy) // 800)].tolist() + [a.xy[-1].tolist()], (215, 30, 35), 2)
        if v["points"]:
            r = 2.5 / k
            for p in d.points[::max(1, len(d.points) // 1500)]:
                Kit.polygon(painter, place, Kit.box(p[2] - r, p[1] - r, p[2] + r, p[1] + r), (215, 30, 35), None)


class Tool_ImportLandXML:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "import_landxml.png"), "MenuText": "LandXMLを読み込む",
                "ToolTip": "LandXML・J-LandXML（3次元設計データ）の面・中心線・横断面・座標点を図面に読み込みます。横断面をつないで、設計の面も作れます"}

    def Activated(self):
        found = ask_file()
        if not found:
            return
        data, title = found
        dlg = LandXMLDialog(data, title, FreeCADGui.getMainWindow())
        if not dlg.run():
            return
        v, origin = dlg.values(), dlg.place.origin(dlg.low)
        doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("LandXML")
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t(*TITLE), initial_text=_t("図面に描いています...", "Drawing..."))
                with undo_step(doc, "Import LandXML"):
                    draw(doc, data, title, v, origin, lambda n: bar.update(int(n)))
                    doc.recompute()
        except Exception as e:
            Site.failed("ImportLandXML", e)
            return
        Site.show(not v["surfaces"] and not v["skin"])
        Site.done(_t("読み込みました", "Imported"), [title, "", Site.origin_line(origin, dlg.low),
                  _t("・次に読み込む点群や PLATEAU の建物は、同じ位置に合わせられます", "- Point clouds and PLATEAU buildings imported next can line up with this")])


FreeCADGui.addCommand("Ring_ImportLandXML", Tool_ImportLandXML())

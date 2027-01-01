# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/ImportPLATEAU.py
"""PLATEAU（国土交通省の3D都市モデル）の建物・橋・道路・地形を、場所を決めて図面に読み込む"""
import math
import os

import FreeCAD
import FreeCADGui
import numpy as np
import Part

import Core.CityFile as City
import Core.MakeKit as Kit
import Core.MapPlace as MapPlace
import Core.Progress as Progress
import Core.SiteData as Site
import Core.Survey as Survey
import Core.TerrainModel as TerrainModel
from Core.Language import tr as _t
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.Undo import undo_step
from Tool.Construction.MakeMapTerrain import problem

TITLE = ("PLATEAUの街を読み込む", "Import a PLATEAU City")
CREDIT = ("国土交通省 Project PLATEAU の3D都市モデル", "3D city models by Project PLATEAU, MLIT Japan")
COLORS = np.array([(0.66, 0.42, 0.36), (0.90, 0.88, 0.83), (0.60, 0.60, 0.60), (0.80, 0.82, 0.85), (0.48, 0.50, 0.54), (0.55, 0.66, 0.42)])
SINGLE = 400                                    # 1棟ずつに分けてよい数
KINDS = ("bldg", "brid", "tran", "dem")


def message(error):
    return {"offline": _t("データを受け取れませんでした。\nインターネットにつながっているか確かめて、少し待ってからもう一度押してください。", "The data could not be downloaded.\nCheck the internet connection and try again in a moment."),
            "server": _t("PLATEAUの窓口から、正しい答えが返りませんでした。\n少し待ってからもう一度押すか、ダウンロードしたファイルから読み込んでください。", "The PLATEAU service did not answer correctly.\nTry again later, or import a downloaded file."),
            "none": _t("この範囲には、PLATEAUのデータがありませんでした。\nまだ作られていない市町村かもしれません。", "There is no PLATEAU data in this area.\nThe city may not be covered yet."),
            "not_citygml": _t("CityGML（.gml）のファイルとして読めませんでした。", "The file could not be read as CityGML (.gml).")}.get(error.reason, str(error))


def load(v, step, say=lambda text: None):
    """探して、受け取って、読む。戻り値: (建物などの一覧, 地形の三角形, 町の名前)"""
    box, names = City.around(*v["place"], v["far"]), []
    if v["file"]:
        sources = City.local(v["file"], box, v["kinds"])
    else:
        say(_t("データのある場所を調べています...", "Looking for the data..."))
        sources, names = City.search(box, v["kinds"])
    if not sources:
        raise City.CityError("none")
    items, land, seen = [], [], set()
    for i, s in enumerate(sources):
        a, w = 5 + 75 * i / len(sources), 75 / len(sources)
        say(_t(f"{i + 1} / {len(sources)} 個目のファイルを受け取っています...", f"Getting file {i + 1} of {len(sources)}..."))
        stream = s.open(lambda u: step(a + 0.5 * w * u))
        say(_t(f"{i + 1} / {len(sources)} 個目のファイルを読んでいます...", f"Reading file {i + 1} of {len(sources)}..."))
        with stream:
            found, ground = City.parse(stream, box, lambda n: step(a + 0.5 * w + 0.5 * w * (1 - 0.97 ** n)))
        for item in found:
            ring = (item.foot[0] if item.foot else next(iter(item.faces.values()))[0][1])[0]
            key = (item.kind, len(ring), *np.round(ring.mean(0)[:2] * 2e5).astype(int).tolist())      # となりの町のデータと重なっている物は、1つにする
            if key not in seen:
                seen.add(key)
                items.append(item)
        if len(ground):
            land.append(ground)
    ground = np.concatenate(land) if land else np.zeros((0, 3, 3))
    if not items and not len(ground):
        raise City.CityError("none")
    return items, ground, names


def zone_of(v):
    return v["zone"] or Survey.nearest_zone(*v["place"])


def draw(doc, items, land, v, label, place_row, step):
    zone = zone_of(v)

    def _plane(lat, lon):
        return Site.plane(zone, lat, lon)
    parts = {}
    for kind in ("Building", "Bridge", "Road"):
        chosen = [q for q in items if q.kind == kind]
        if chosen:
            parts[kind] = (chosen, *City.mesh_of(chosen, v["level"], _plane))
    ground = None
    if len(land):
        flat = land.reshape(-1, 3)
        north, east = _plane(flat[:, 0], flat[:, 1])
        p, back = np.unique(np.round(np.stack([north, east, flat[:, 2]], 1), 3), axis=0, return_inverse=True)
        t = back.reshape(-1, 3)
        up = City.facing(p, t)
        t[up < 0] = t[up < 0][:, [0, 2, 1]]
        ground = p, t[np.abs(up) > 1e-6]
    step(84)
    heights = [q[1] for k, q in parts.items() if k != "Road" and len(q[1])] + ([ground[0]] if ground else [])
    floor = min(p[:, 2].min() for p in heights) if heights else 0.0
    road = parts.get("Road")
    flat_road = bool(road and len(road[1]) and np.abs(road[1][:, 2]).max() < 1e-6)
    if flat_road:
        road[1][:, 2] = floor                       # 高さのない道路は、いちばん低い所に平らに置く
    every = [q[1] for q in parts.values() if len(q[1])] + ([ground[0]] if ground else [])
    feet = []
    for item in items:
        if item.kind == "Building" and v["foot"]:
            for rings in item.foot[:1]:
                for r in rings:
                    n, e = _plane(r[:, 0], r[:, 1])
                    feet.append(np.stack([n, e, np.zeros(len(r))], 1))
    if not every and not feet:
        raise City.CityError("none")
    origin = place_row.origin(np.concatenate(every or feet).min(0))
    top = Site.new_group(doc, "PLATEAU", f"PLATEAU {label}", origin)
    top.addProperty("App::PropertyString", "Source", "Survey", "Data source")
    top.Source = _t(*CREDIT)
    names = {"Building": (_t("建物", "Buildings"), COLORS[1]), "Bridge": (_t("橋", "Bridges"), COLORS[3]), "Road": (_t("道路", "Roads"), COLORS[4])}
    for kind, (chosen, points, faces, kinds, owner) in parts.items():
        if not len(faces):
            continue
        name, color = names[kind]
        kinds = np.where((kinds == City.OTHER) & (City.facing(points, faces) > 0.5) & (kind == "Building"), City.ROOF, kinds)
        paint = COLORS[kinds]
        if kind == "Building" and v["single"] and len(chosen) <= SINGLE:
            group = Site.new_group(doc, "Buildings", name, parent=top)
            for i, item in enumerate(chosen):
                mine = faces[owner == i]
                if not len(mine):
                    continue
                used, back = np.unique(mine, return_inverse=True)
                obj = Site.add_mesh(doc, group, "Building", item.name or _t(f"建物 {i + 1}", f"Building {i + 1}"), points[used], back.reshape(-1, 3), origin, tuple(color), paint[owner == i])
                for form, key, note, value in (("Float", "MeasuredHeight", "Measured height (m)", item.height or 0.0), ("Integer", "Storeys", "Storeys above ground", int(item.floors or 0)), ("String", "GmlId", "ID in the PLATEAU data", item.key)):
                    obj.addProperty(f"App::Property{form}", key, "PLATEAU", note)
                    setattr(obj, key, value)
        else:
            Site.add_mesh(doc, top, kind, _t(f"{name}（{len(chosen):,}）", f"{name} ({len(chosen):,})"), points, faces, origin, tuple(color), paint)
    step(92)
    if ground:
        high = ground[0][:, 2]
        Site.add_mesh(doc, top, "Ground", _t("地形", "Ground"), *ground, origin, tuple(COLORS[5]), TerrainModel.paint(high, np.zeros(len(high), bool), ground[1], len(ground[1])))
    if feet:
        wires = [Part.makePolygon(p + p[:1]) for p in (Site.vectors(f, (origin[0], origin[1], 0.0)) for f in feet)]
        Site.add_shape(doc, top, "Footprints", _t("建物の外形線（高さ 0）", "Building outlines (height 0)"), Part.makeCompound(wires), (0.15, 0.15, 0.18), 1)
    return top, origin, flat_road, {k: len(q[0]) for k, q in parts.items()}, sum(len(q[2]) for q in parts.values()) + (len(ground[1]) if ground else 0)


class PLATEAUDialog(Kit.KitDialog):
    PICTURE = (400, 380)

    def __init__(self, parent=None):
        super(PLATEAUDialog, self).__init__(_t(*TITLE), parent)
        self.btn_make.setText(_t("読み込む", "Import"))
        self.file, self.spot = "", None
        self.combo_from = self.combo(_t("データ:", "Data:"), [_t("インターネットから受け取る（おすすめ）", "Download (recommended)"), _t("ダウンロード済みのファイル（.zip / .gml）", "Downloaded file (.zip / .gml)")])
        self.btn_file = self.button(_t("ファイルを選ぶ...", "Choose a file..."), self.pick)
        self.edit = self.line(_t("場所:", "Place:"), _t("GoogleマップのURL、または 35.6812, 139.7671", "Google Maps URL, or 35.6812, 139.7671"), limit=3000)
        self.btn_map = self.button(_t("Googleマップを開く", "Open Google Maps"), self.open_map)
        self.spin_far = self.spin(_t("中心からの距離:", "Distance from the center:"), 200, 30, 2000, 50, " m", 0)
        self.chk_bldg = self.check(_t("建物", "Buildings"), True)
        self.chk_brid = self.check(_t("橋", "Bridges"))
        self.chk_tran = self.check(_t("道路", "Roads"))
        self.chk_dem = self.check(_t("地形（ファイルが大きく、時間がかかります）", "Ground (large files, takes time)"))
        self.combo_level = self.combo(_t("建物の細かさ:", "Building detail:"), [_t("箱の形（軽い）", "Boxes (light)"), _t("屋根の形まで（ある所だけ）", "With roof shapes (where available)"), _t("いちばん細かい形（窓など。重い）", "Finest (windows etc., heavy)")], 1)
        self.chk_single = self.check(_t(f"1棟ずつ別の物にする（{SINGLE}棟まで）", f"One object per building (up to {SINGLE})"))
        self.chk_foot = self.check(_t("建物の外形線も描く（平面図用）", "Also draw building outlines (for plans)"))
        zones = [_t("自動（場所から選ぶ）", "Automatic (from the place)")] + [_t(f"第{n}系", f"Zone {n}") for n in range(1, 20)]
        self.combo_zone = self.combo(_t("平面直角座標系:", "Plane rectangular CS:"), zones)
        self.place_row = Site.PlaceRow(self)
        try:                                        # Googleマップの URL をコピーしてあれば、初めから入れておく
            copied = str(QtWidgets.QApplication.clipboard().text() or "")
            if "google." in copied and "/maps" in copied and len(copied) < 3000:
                self.edit.setText(copied.strip())
        except Exception:
            pass
        self.start()

    def pick(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, _t("PLATEAUのファイルを選ぶ", "Choose a PLATEAU file"), "", "CityGML (*.zip *.gml);;All Files (*)")
        if not path:
            return
        self.file = path
        self.combo_from.setCurrentIndex(1)
        try:
            self.spot = City.middle(path)
        except Exception as e:
            FreeCAD.Console.PrintError(f"ImportPLATEAU: {e}\n")
            self.spot = None
        self.refresh()

    def open_map(self):
        lat, lon = self.place()[0] or (35.6812, 139.7671)
        QtGui.QDesktopServices.openUrl(QtCore.QUrl(f"https://www.google.com/maps/@{lat:.6f},{lon:.6f},17z"))

    def place(self):
        """((緯度, 経度) か None, 読めない理由)"""
        text = str(self.edit.text()).strip()
        if not text:
            return (self.spot, "") if self.combo_from.currentIndex() == 1 and self.spot else (None, "empty")
        try:
            found = MapPlace.read(text)
        except MapPlace.PlaceError as e:
            return None, e.reason
        spot = found.pin or found.center
        return (spot, "") if MapPlace.in_japan(*spot) else (None, "abroad")

    def values(self):
        kinds = [k for k, b in zip(KINDS, (self.chk_bldg, self.chk_brid, self.chk_tran, self.chk_dem)) if b.isChecked()]
        return {"file": self.file if self.combo_from.currentIndex() == 1 else "", "place": self.place()[0], "far": self.spin_far.value(), "kinds": kinds, "level": (1, 2, 4)[self.combo_level.currentIndex()],
                "single": self.chk_single.isChecked(), "foot": self.chk_foot.isChecked(), "zone": self.combo_zone.currentIndex()}

    def status(self):
        v = self.values()
        own = self.combo_from.currentIndex() == 1
        self.btn_file.setEnabled(own)
        for w in (self.combo_level, self.chk_single, self.chk_foot):
            w.setEnabled(self.chk_bldg.isChecked())
        lines, notes, good = [], self.place_row.status(), True
        if own:
            lines.append(f"<b>{os.path.basename(self.file)}</b>" if self.file else _t("ファイルを選んでください。", "Choose a file."))
            good = bool(self.file)
        spot, reason = self.place()
        if spot:
            lines += ["<b>" + _t(f"緯度 {spot[0]:.5f}　経度 {spot[1]:.5f}", f"Latitude {spot[0]:.5f}, longitude {spot[1]:.5f}") + "</b>",
                      _t(f"{2 * v['far']:,.0f} m 四方・平面直角座標系 第{zone_of(v)}系", f"{2 * v['far']:,.0f} m square, plane rectangular CS zone {zone_of(v)}")]
        else:
            good = False
            notes.append(_t("場所を入れてください。Googleマップで場所を画面の中心に合わせ、上のアドレス欄のURLを貼り付けます。", "Enter a place. In Google Maps, put the place in the middle and paste the URL from the address bar.") if reason == "empty" else problem(reason))
        if not v["kinds"]:
            good = False
            notes.append(_t("読み込む物を選んでください。", "Choose something to import."))
        if v["far"] > 700:
            notes.append(_t("範囲が広いと、受け取るファイルが増えて、画面の動きも重くなります。", "A wide area means more files to download and a slower view."))
        if not own:
            notes.append(_t("押したときに、PLATEAUの公式の窓口から受け取ります。1区画（約1 km四方）が数十 MB になることもあります。", "Data is downloaded from the official PLATEAU service. One tile (about 1 km square) can be tens of MB."))
        lines.append(_t("出典:", "Source:") + " " + _t(*CREDIT))
        return lines, notes, good

    def paint(self, painter, width, height):
        """読む範囲と、1 km ごとの地図の区画"""
        v = self.values()
        far = v["far"]
        spot = v["place"] or (35.6812, 139.7671)
        box = City.around(*spot, far)
        kx, ky = 111320.0 * math.cos(math.radians(spot[0])), 111000.0
        place, k = Kit.fit([(-1.5 * far, -1.5 * far), (1.5 * far, 1.5 * far)], width, height, 4)

        def _at(lat, lon):
            return (lon - spot[1]) * kx, (lat - spot[0]) * ky
        Kit.polygon(painter, place, Kit.box(-1.6 * far, -1.6 * far, 1.6 * far, 1.6 * far), (236, 240, 232), None)
        wide = City.around(*spot, 1.6 * far)
        for a in range(math.floor(wide[0] * 120), math.ceil(wide[2] * 120) + 1):
            Kit.polyline(painter, place, [_at(a / 120, wide[1]), _at(a / 120, wide[3])], (170, 180, 190))
        for a in range(math.floor(wide[1] * 80), math.ceil(wide[3] * 80) + 1):
            Kit.polyline(painter, place, [_at(wide[0], a / 80), _at(wide[2], a / 80)], (170, 180, 190))
        Kit.polygon(painter, place, [_at(box[0], box[1]), _at(box[0], box[3]), _at(box[2], box[3]), _at(box[2], box[1])], (250, 214, 150) if v["place"] else (225, 225, 225), (215, 90, 30))
        Kit.polygon(painter, place, Kit.circle(0, 0, 5 / k, 16), (215, 30, 35), None)
        Kit.words(painter, place, k, 0, -1.25 * far, 2 * far, 0.16 * far, f"{2 * far:,.0f} m")


class Tool_ImportPLATEAU:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "import_plateau.png"), "MenuText": "PLATEAUの街を読み込む",
                "ToolTip": "GoogleマップのURLを貼ると、国土交通省の3D都市モデル（PLATEAU）から、まわりの本物の建物・橋・道路・地形を読み込みます"}

    def Activated(self):
        dlg = PLATEAUDialog(FreeCADGui.getMainWindow())
        if not dlg.run():
            return
        v = dlg.values()
        doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("PLATEAU")
        try:
            with Progress.ProgressManager() as bar:
                now = [2]

                def _step(n):
                    now[0] = int(n)
                    bar.update(now[0])
                bar.start(title=_t(*TITLE), initial_text=_t("準備しています...", "Preparing..."))
                items, land, names = load(v, _step, lambda text: bar.update(now[0], text))
                bar.update(82, _t("図面に入れています...", "Adding it to the drawing..."))
                label = _t("・", ", ").join(names) or f"{v['place'][0]:.4f}, {v['place'][1]:.4f}"
                with undo_step(doc, "Import PLATEAU"):
                    _top, origin, flat_road, counts, faces = draw(doc, items, land, v, label, dlg.place_row, _step)
                    doc.recompute()
        except City.CityError as e:
            FreeCAD.Console.PrintError(f"ImportPLATEAU: {e}\n")
            QtWidgets.QMessageBox.warning(None, _t(*TITLE), message(e))
            return
        except Exception as e:
            Site.failed("ImportPLATEAU", e)
            return
        Site.show()
        words = {"Building": _t("建物", "Buildings"), "Bridge": _t("橋", "Bridges"), "Road": _t("道路", "Roads")}
        lines = [label, ""] + [_t("・", "- ") + f"{words[k]}: {n:,}" for k, n in counts.items()] + [_t(f"・三角形: {faces:,}", f"- Triangles: {faces:,}"), Site.origin_line(origin, Site.plane(zone_of(v), *v["place"])),
                 _t(f"・平面直角座標系 第{zone_of(v)}系", f"- Plane rectangular CS zone {zone_of(v)}")]
        if flat_road:
            lines.append(_t("・道路は高さのないデータなので、いちばん低い所に平らに置きました", "- The road data has no height, so it lies flat at the lowest level"))
        lines += ["", _t("出典: ", "Source: ") + _t(*CREDIT), _t("作った物を公開したり配ったりするときは、この出典を書いてください。", "Show this credit when you publish or share the model."),
                  _t("建物の大きさは、おおよその形です。測量や設計の根拠には使えません。", "Building shapes are approximate. Not for surveying or as a basis for design.")]
        Site.done(_t("読み込みました", "Imported"), lines)


FreeCADGui.addCommand("Ring_ImportPLATEAU", Tool_ImportPLATEAU())

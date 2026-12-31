# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeMapTerrain.py
"""地図の場所と距離、縮尺から、本物の地形を作る（標高は国土地理院）"""
import os

import FreeCAD
import FreeCADGui
import Mesh
import numpy as np
import Part

import Core.ElevationTiles as ElevationTiles
import Core.MapPlace as MapPlace
import Core.Progress as Progress
import Core.TerrainModel as TerrainModel
from Core.Controller import TranslatedDialog
from Core.Language import get_language
from Core.QtCompat import QtCore, QtGui, QtWidgets

CELLS = (150, 300, 500)                         # 細かさごとの、1辺のます目の数
SOLID_CELLS = (60, 120, 200)                    # ソリッドのとき
SEA_STEP = 0.6                                  # 模型で、海を下げる深さ（mm）
CREDIT = "国土地理院 標高タイル（基盤地図情報数値標高モデル）を加工して作成"
CREDIT_EN = "Made by processing Elevation Tiles (Digital Elevation Model) by the Geospatial Information Authority of Japan"


def _t(ja, en):
    return en if get_language() == "English" else ja


def examples():
    """名前, 緯度, 経度, 距離（km）, 縮尺"""
    return [(_t("富士山", "Mt. Fuji"), 35.3606, 138.7274, 10.0, 100000),
            (_t("桜島", "Sakurajima"), 31.5905, 130.6571, 7.0, 70000),
            (_t("阿蘇山", "Mt. Aso"), 32.8950, 131.0850, 14.0, 140000),
            (_t("江の島", "Enoshima"), 35.2995, 139.4800, 0.6, 6000)]


def problem(reason):
    return {
        "short_link": _t("「maps.app.goo.gl」の短いリンクは読めません。ブラウザーで開いて、上のアドレス欄のURLをコピーしてください。",
                         "Short links (maps.app.goo.gl) cannot be read. Open the link in a browser and copy the address from the address bar."),
        "range": _t("緯度・経度の値が正しくありません。", "The latitude or longitude is out of range."),
        "abroad": _t("日本の外です。今は日本国内だけに対応しています。", "Only places in Japan are supported for now."),
    }.get(reason, _t("場所を読み取れません。GoogleマップのURLか、「35.3606, 138.7274」のように入れてください。",
                     "The place could not be read. Paste a Google Maps URL, or type it like 35.3606, 138.7274."))


# ---------------------------------------------------------------- 地形を作る
class Terrain:
    """計算した地形。points と triangles は mm"""
    def __init__(self, place, radius, cells, circle, step=None):
        self.radius = radius
        u, v = TerrainModel.grid(cells, circle)
        self.x, self.y = u * radius, v * radius                          # m
        lat, lon = ElevationTiles.LocalPlane(*place).to_globe(self.x, self.y)
        raw, self.used = ElevationTiles.heights(lat, lon, 2.0 * radius / cells, step)
        self.sea = ~np.isfinite(raw)
        self.height = np.where(self.sea, 0.0, raw)

    def _levels(self, scale, factor, base):
        """模型にしたときの、底からの高さ（mm）"""
        z = base + (self.height - float(self.height.min())) * 1000.0 / scale * factor
        if self.sea.any() and not self.sea.all():
            z = np.where(self.sea, np.maximum(z - SEA_STEP, 0.4), z)     # 海岸の形が分かるように、海を一段下げる
        return z

    def solid(self, scale, factor, base, round_=0.0):
        """なめらかな面1枚と壁・底で閉じたソリッド。round_ は円で切り取るときの半径（mm）"""
        z = self._levels(scale, factor, base)
        half = self.radius * 1000.0 / scale
        place, poles, knots, mults = TerrainModel.smooth(z, self.sea, 0.3)
        shape = close_solid((place * half).tolist(), poles.tolist(), knots.tolist(), mults)
        if round_:
            cut = shape.common(Part.makeCylinder(round_, float(poles.max()) + 2.0, FreeCAD.Vector(0, 0, -1)))
            if len(cut.Solids) != 1 or not cut.isValid():
                raise RuntimeError(_t("円に切り取れませんでした。四角で作るか、細かさを下げてみてください。",
                                      "The circle could not be cut. Try a square, or a lower detail."))
            shape = cut.Solids[0]
            z = z[np.hypot(self.x, self.y) * 1000.0 / scale <= round_]
        else:                                   # 計算した体積と、できた体積を比べる
            step = 2.0 * half / (len(z) - 1)
            expect = float((z[:-1, :-1] + z[1:, :-1] + z[:-1, 1:] + z[1:, 1:]).sum()) / 4.0 * step * step
            if abs(shape.Volume / expect - 1.0) > 0.03:
                FreeCAD.Console.PrintWarning(f"MakeMapTerrain: volume {shape.Volume:.0f} / {expect:.0f}\n")
        wide = 2.0 * (round_ or half)
        return shape, (wide, wide, float(z.max()))

    def model(self, scale, factor, base):
        """底の付いた模型"""
        k = 1000.0 / scale
        z = self._levels(scale, factor, base)
        points, triangles, count = TerrainModel.solid(self.x * k, self.y * k, z)
        return points, triangles, TerrainModel.paint(self.height, self.sea, triangles, count)

    def ground(self):
        """実寸の面。高さは標高のまま"""
        triangles = TerrainModel.surface(*self.height.shape)
        points = np.stack([self.x.ravel(), self.y.ravel(), self.height.ravel()], 1) * 1000.0
        return points, triangles, TerrainModel.paint(self.height, self.sea, triangles, len(triangles))


def close_solid(place, poles, knots, mults):
    """制御点から地形の面を作り、まっすぐな壁4枚と底を付けて閉じる"""
    V = FreeCAD.Vector
    n = len(place)
    surface = Part.BSplineSurface()
    surface.buildFromPolesMultsKnots(
        [[V(place[i], place[j], poles[j][i]) for j in range(n)] for i in range(n)],
        mults, mults, knots, knots, False, False, 3, 3)
    a, b = place[0], place[-1]
    corners = [(a, a, poles[0][0]), (b, a, poles[0][-1]), (b, b, poles[-1][-1]), (a, b, poles[-1][0])]
    u0, u1, v0, v1 = surface.bounds()
    rims = [surface.vIso(v0), surface.uIso(u1), surface.vIso(v1), surface.uIso(u0)]     # 手前・右・奥・左のふち
    faces = [surface.toShape()]
    for i, rim in enumerate(rims):
        (x1, y1, z1), (x2, y2, z2) = corners[i], corners[(i + 1) % 4]
        edges = [rim.toShape(), Part.makeLine(V(x2, y2, z2), V(x2, y2, 0)),
                 Part.makeLine(V(x2, y2, 0), V(x1, y1, 0)), Part.makeLine(V(x1, y1, 0), V(x1, y1, z1))]
        faces.append(Part.Face(Part.Wire(Part.__sortEdges__(edges))))
    floor = [V(x, y, 0) for x, y, _z in corners]
    faces.append(Part.Face(Part.makePolygon(floor + floor[:1])))
    joined = Part.makeCompound(faces)
    joined.sewShape()
    if len(joined.Shells) != 1 or not joined.Shells[0].isClosed():
        raise RuntimeError(_t("ソリッドを閉じられませんでした。細かさを下げてみてください。",
                              "The solid could not be closed. Try a lower detail."))
    shape = Part.makeSolid(joined.Shells[0])
    if shape.Volume < 0.0:
        shape.reverse()
    if not shape.isValid():
        raise RuntimeError(_t("ソリッドの形が正しくできませんでした。細かさを下げてみてください。",
                              "The solid is not valid. Try a lower detail."))
    return shape


def add_facts(obj, facts):
    for kind, name, note, value in facts:
        obj.addProperty(f"App::Property{kind}", name, "Map", note)
        setattr(obj, name, value)


def add_solid(doc, label, shape, facts):
    obj = doc.addObject("Part::Feature", "Map_Terrain")
    obj.Label = label
    obj.Shape = shape
    add_facts(obj, facts)
    view = getattr(obj, "ViewObject", None)
    if view is not None:
        view.ShapeColor = TerrainModel.RAMP[1][1]
    return obj


def add_object(doc, label, points, triangles, colors, facts):
    mesh = Mesh.Mesh(([FreeCAD.Vector(*p) for p in points.tolist()], [tuple(t) for t in triangles.tolist()]))
    obj = doc.addObject("Mesh::Feature", "Map_Terrain")
    obj.Label = label
    obj.Mesh = mesh
    add_facts(obj, facts)
    obj.addProperty("App::PropertyColorList", "FaceColors", "Map", "Color of each triangle")
    obj.FaceColors = [tuple(c) for c in colors.tolist()]
    view = getattr(obj, "ViewObject", None)
    if view is not None:
        view.ShapeColor = TerrainModel.RAMP[1][1]
        try:
            view.DisplayMode = "Shaded"
            if obj.Mesh.CountFacets == len(colors):
                view.Coloring = True            # 三角形ごとの色で表示する
        except Exception as e:
            FreeCAD.Console.PrintWarning(f"MakeMapTerrain: {e}\n")
    return obj


# ---------------------------------------------------------------- 画面
class MapTerrainDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(MapTerrainDialog, self).__init__(parent)
        self.setWindowTitle(_t("本物の地形を作る", "Real Terrain from a Map"))
        self.resize(560, 560)
        self.place, self.name = None, ""
        layout = QtWidgets.QVBoxLayout(self)
        intro = QtWidgets.QLabel(_t(
            "Googleマップで作りたい場所を画面の中心に合わせ、上のアドレス欄のURLをコピーして貼り付けます。",
            "In Google Maps, put the place in the middle of the screen, copy the URL from the address bar, and paste it below."))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        form = QtWidgets.QFormLayout()
        layout.addLayout(form)

        self.edit = QtWidgets.QLineEdit()
        self.edit.setPlaceholderText(_t("GoogleマップのURL、または 35.3606, 138.7274", "Google Maps URL, or 35.3606, 138.7274"))
        form.addRow(_t("場所:", "Place:"), self.edit)
        row = QtWidgets.QHBoxLayout()
        self.btn_map = QtWidgets.QPushButton(_t("Googleマップを開く", "Open Google Maps"))
        self.combo_example = QtWidgets.QComboBox()
        self.combo_example.addItems([_t("例から選ぶ", "Choose an example")] + [e[0] for e in examples()])
        row.addWidget(self.btn_map)
        row.addWidget(self.combo_example)
        form.addRow("", row)
        self.lbl_place = QtWidgets.QLabel()
        self.lbl_place.setWordWrap(True)
        form.addRow("", self.lbl_place)
        self.chk_pin = QtWidgets.QCheckBox(_t("画面の中心ではなく、ピンの位置を中心にする", "Use the pin instead of the middle of the map"))
        self.chk_pin.setEnabled(False)
        form.addRow("", self.chk_pin)

        self.spin_far = self._spin(0.1, 50.0, 1.0, 2, " km", 0.5)
        form.addRow(_t("中心からの距離:", "Distance from the center:"), self.spin_far)
        self.combo_shape = QtWidgets.QComboBox()
        self.combo_shape.addItems([_t("四角", "Square"), _t("円", "Circle")])
        form.addRow(_t("切り取る形:", "Outline:"), self.combo_shape)
        self.combo_kind = QtWidgets.QComboBox()
        self.combo_kind.addItems([_t("模型（底付き。3Dプリント用）", "Model (solid with a base, for 3D printing)"),
                                  _t("実寸の地形（面だけ。道路や土量の計算用）", "Real-size ground (surface only, for roads and earthwork)"),
                                  _t("ソリッド（穴あけ・切り取り・組み合わせ用）", "Solid (for cutting, drilling and combining)")])
        form.addRow(_t("作る物:", "Make:"), self.combo_kind)
        self.combo_way = QtWidgets.QComboBox()
        self.combo_way.addItems([_t("縮尺で決める", "Set the scale"), _t("できあがりの大きさで決める", "Set the finished size")])
        form.addRow(_t("大きさの決め方:", "Size by:"), self.combo_way)
        self.spin_scale = self._spin(100, 5000000, 10000, 0, "", 1000)
        self.spin_scale.setPrefix("1 / ")
        self.spin_scale.setGroupSeparatorShown(True)
        form.addRow(_t("縮尺:", "Scale:"), self.spin_scale)
        self.spin_size = self._spin(20.0, 2000.0, 200.0, 1, " mm", 10.0)
        form.addRow(_t("できあがりの幅:", "Finished width:"), self.spin_size)
        self.spin_high = self._spin(0.5, 10.0, 1.0, 1, _t(" 倍", " x"), 0.5)
        form.addRow(_t("高さの強調:", "Height x:"), self.spin_high)
        self.spin_base = self._spin(1.0, 100.0, 3.0, 1, " mm", 1.0)
        form.addRow(_t("底の厚さ:", "Base thickness:"), self.spin_base)
        self.combo_fine = QtWidgets.QComboBox()
        self.combo_fine.addItems([_t("粗い（速い）", "Coarse (fast)"), _t("標準", "Standard"), _t("細かい（重い）", "Fine (heavy)")])
        self.combo_fine.setCurrentIndex(1)
        form.addRow(_t("細かさ:", "Detail:"), self.combo_fine)

        self.lbl_info = QtWidgets.QLabel()
        self.lbl_info.setWordWrap(True)
        layout.addWidget(self.lbl_info)
        credit = QtWidgets.QLabel(_t(
            "標高は、押したときに国土地理院からダウンロードします（インターネットが必要です）。測量や設計の根拠には使えません。",
            "Elevations are downloaded from the Geospatial Information Authority of Japan when you press the button "
            "(internet required). Not for surveying or as a basis for design."))
        credit.setWordWrap(True)
        credit.setStyleSheet("color:#6E737D;")
        layout.addWidget(credit)
        layout.addStretch(1)
        buttons = QtWidgets.QHBoxLayout()
        self.btn_ok = QtWidgets.QPushButton(_t("地形を作る", "Make the terrain"))
        self.btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        self.btn_ok.clicked.connect(self.accept)
        btn_cancel = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)
        buttons.addWidget(self.btn_ok, 2)
        buttons.addWidget(btn_cancel, 1)
        layout.addLayout(buttons)

        try:                                    # Googleマップの URL をコピーしてあれば、初めから入れておく
            copied = str(QtWidgets.QApplication.clipboard().text() or "")
            if "google." in copied and "/maps" in copied and len(copied) < 3000:
                self.edit.setText(copied.strip())
        except Exception:
            pass
        self.edit.textChanged.connect(self.refresh)
        self.btn_map.clicked.connect(self.open_map)
        self.combo_example.currentIndexChanged.connect(self.use_example)
        self.chk_pin.toggled.connect(self.refresh)
        for combo in (self.combo_shape, self.combo_kind, self.combo_way, self.combo_fine):
            combo.currentIndexChanged.connect(self.refresh)
        for spin in (self.spin_far, self.spin_scale, self.spin_size, self.spin_high, self.spin_base):
            spin.valueChanged.connect(self.refresh)
        self.refresh()

    @staticmethod
    def _spin(low, high, value, decimals, suffix, step):
        spin = QtWidgets.QDoubleSpinBox()
        spin.setDecimals(decimals)
        spin.setRange(low, high)
        spin.setSingleStep(step)
        spin.setValue(value)
        spin.setSuffix(suffix)
        return spin

    def open_map(self):
        lat, lon = self.place or examples()[0][1:3]
        QtGui.QDesktopServices.openUrl(QtCore.QUrl(MapPlace.google_url(lat, lon)))

    def use_example(self, index):
        if index <= 0:
            return
        _name, lat, lon, far, scale = examples()[index - 1]
        self.combo_way.setCurrentIndex(0)
        self.spin_far.setValue(far)
        self.spin_scale.setValue(scale)
        self.edit.setText(f"{lat}, {lon}")

    def _read(self):
        """場所の欄を読む。読めなければ理由を返す"""
        self.place, self.name = None, ""
        text = str(self.edit.text())
        found = None
        try:
            found = MapPlace.read(text)
        except MapPlace.PlaceError as e:
            reason = e.reason
        self.chk_pin.setEnabled(bool(found and found.pin and found.pin != found.center))
        if found is None:
            return reason if text.strip() else "empty"
        place = found.pin if self.chk_pin.isEnabled() and self.chk_pin.isChecked() else found.center
        if not MapPlace.in_japan(*place):
            return "abroad"
        self.place, self.name = place, found.name
        for name, lat, lon, _far, _scale in examples():
            if (lat, lon) == place:
                self.name = name
        return ""

    def real(self):
        return self.combo_kind.currentIndex() == 1

    def cells(self):
        return (SOLID_CELLS if self.combo_kind.currentIndex() == 2 else CELLS)[self.combo_fine.currentIndex()]

    def refresh(self, *_args):
        reason = self._read()
        if reason == "empty":
            self.lbl_place.setText(_t("場所を入れてください。", "Enter a place."))
        elif reason:
            self.lbl_place.setText(f"<span style='color:#b34700;'>{problem(reason)}</span>")
        else:
            lat, lon = self.place
            self.lbl_place.setText(_t(f"<b>緯度 {lat:.5f}　経度 {lon:.5f}</b>", f"<b>Latitude {lat:.5f}, longitude {lon:.5f}</b>"))
        real, by_size = self.real(), self.combo_way.currentIndex() == 1
        wide = self.spin_far.value() * 2.0e6                              # 実際の幅（mm）
        other, value = ((self.spin_scale, wide / self.spin_size.value()) if by_size
                        else (self.spin_size, wide / self.spin_scale.value()))
        other.blockSignals(True)
        other.setValue(value)
        other.blockSignals(False)
        self.combo_way.setEnabled(not real)
        self.spin_scale.setEnabled(not real and not by_size)
        self.spin_size.setEnabled(not real and by_size)
        self.spin_high.setEnabled(not real)
        self.spin_base.setEnabled(not real)

        far = self.spin_far.value()
        gap = far * 2000.0 / self.cells()
        lines = [_t(f"実際の広さ: {far * 2:g} km {'の円' if self.combo_shape.currentIndex() else '四方'}、点の間隔: 約 {gap:.1f} m",
                    f"Real area: {far * 2:g} km {'across (circle)' if self.combo_shape.currentIndex() else 'square'}, "
                    f"one point about every {gap:.1f} m")]
        notes, good = [], not reason
        if real:
            lines.insert(0, _t("<b>実寸（1 / 1）。高さは標高のまま</b>", "<b>Real size (1 / 1), true elevations</b>"))
        else:
            size, scale = (self.spin_size.value(), value) if by_size else (value, self.spin_scale.value())
            tall = 100.0 * 1000.0 / scale * self.spin_high.value()
            lines.insert(0, _t(f"<b>できあがりの幅 {size:.1f} mm、縮尺 1 / {scale:,.0f}</b>（高低差 100 m が {tall:.1f} mm になります）",
                               f"<b>{size:.1f} mm wide at 1 / {scale:,.0f}</b> (100 m of height becomes {tall:.1f} mm)"))
            if not 20.0 <= size <= 2000.0:
                good = False
                notes.append(_t("できあがりの幅が 20～2,000 mm になるように、縮尺か距離を変えてください。",
                                "Change the scale or distance so that the width is between 20 and 2,000 mm."))
            elif size > 256.0:
                notes.append(_t("多くの3Dプリンターの台（220～256 mm）より大きくなります。", "Larger than most 3D printer beds (220 to 256 mm)."))
        if self.combo_kind.currentIndex() == 2:
            notes.append(_t("なめらかな1枚の面にするので、細かい谷や尾根は少し丸くなり、標高の色分けは付きません。",
                            "The ground becomes one smooth face: fine ridges are slightly rounded, and there are no elevation colors."))
        if gap < 4.0:
            notes.append(_t("細かい測量データがない場所では、約10m間隔のデータをなめらかにつなぎます。",
                            "Where no detailed survey exists, data at about 10 m spacing is smoothed."))
        self.lbl_info.setText("<br>".join(lines + [f"<span style='color:#b34700;'>{n}</span>" for n in notes]))
        self.btn_ok.setEnabled(good)

    def values(self):
        by_size = self.combo_way.currentIndex() == 1
        wide = self.spin_far.value() * 2.0e6
        return {"place": self.place, "name": self.name, "radius": self.spin_far.value() * 1000.0,
                "circle": self.combo_shape.currentIndex() == 1, "real": self.real(),
                "solid": self.combo_kind.currentIndex() == 2,
                "scale": wide / self.spin_size.value() if by_size else self.spin_scale.value(),
                "factor": self.spin_high.value(), "base": self.spin_base.value(),
                "cells": self.cells()}


# ---------------------------------------------------------------- コマンド
def data_names(used):
    names = {"dem1a_png": _t("約1m間隔（航空レーザー測量）", "about 1 m (airborne laser)"),
             "dem5a_png": _t("約5m間隔（航空レーザー測量）", "about 5 m (airborne laser)"),
             "dem5b_png": _t("約5m間隔（写真測量）", "about 5 m (photogrammetry)"),
             "dem5c_png": _t("約5m間隔（写真測量）", "about 5 m (photogrammetry)"),
             "dem_png": _t("約10m間隔（地形図の等高線）", "about 10 m (map contours)")}
    out = []
    for kind in used:
        if names[kind] not in out:
            out.append(names[kind])
    return _t("、", ", ").join(out)


class Tool_MakeMapTerrain:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "map_terrain.png").replace("\\", "/"),
            "MenuText": "本物の地形を作る",
            "ToolTip": "GoogleマップのURLと、中心からの距離、縮尺から、日本の本物の山や町の地形を作ります",
        }

    def Activated(self):
        dlg = MapTerrainDialog(parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted or not dlg.place:
            return
        v = dlg.values()
        title = _t("本物の地形を作る", "Real Terrain from a Map")
        doc = None
        try:
            with Progress.ProgressManager() as bar:
                loading = _t("標高データを受け取っています...", "Downloading elevations...")
                bar.start(title=title, initial_text=loading)
                wide = 1.02 if v["solid"] and v["circle"] else 1.0            # 円に切り取る分だけ、少し広く作る
                terrain = Terrain(v["place"], v["radius"] * wide, v["cells"], v["circle"] and not v["solid"],
                                  lambda done: bar.update(5 + 65 * done, loading))
                if terrain.sea.all():
                    bar.close()
                    QtWidgets.QMessageBox.information(None, title, _t(
                        "この範囲には、標高のデータがありませんでした。\n海の上か、日本の外のようです。",
                        "There is no elevation data in this area.\nIt seems to be sea, or outside Japan."))
                    return
                bar.update(72, _t("立体を作っています...", "Building the shape..."))
                if v["solid"]:
                    shape, size = terrain.solid(v["scale"], v["factor"], v["base"],
                                                v["radius"] * 1000.0 / v["scale"] if v["circle"] else 0.0)
                else:
                    points, triangles, colors = (terrain.ground() if v["real"]
                                                 else terrain.model(v["scale"], v["factor"], v["base"]))
                    size = np.ptp(points, axis=0)
                lat, lon = v["place"]
                label = v["name"] or f"{lat:.4f}, {lon:.4f}"
                land = terrain.height[~terrain.sea]
                low, high = float(land.min()), float(land.max())
                facts = [("Float", "Latitude", "Center latitude", lat), ("Float", "Longitude", "Center longitude", lon),
                         ("Float", "Distance", "Distance from the center (m)", v["radius"]),
                         ("Float", "MapScale", "1 / this value", 1.0 if v["real"] else v["scale"]),
                         ("Float", "HeightFactor", "Height exaggeration", 1.0 if v["real"] else v["factor"]),
                         ("Float", "Lowest", "Lowest elevation (m)", low), ("Float", "Highest", "Highest elevation (m)", high),
                         ("String", "Source", "Data source", _t(CREDIT, CREDIT_EN))]
                bar.update(80, _t("FreeCADに入れています...", "Adding it to FreeCAD..."))
                doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Terrain")
                doc.openTransaction("MakeMapTerrain")
                if v["solid"]:
                    add_solid(doc, label, shape, facts)
                else:
                    add_object(doc, label, points, triangles, colors, facts)
                doc.commitTransaction()
                doc.recompute()
                bar.update(100, _t("完了しました", "Done"))
        except ElevationTiles.TileError as e:
            FreeCAD.Console.PrintError(f"MakeMapTerrain: {e}\n")
            QtWidgets.QMessageBox.critical(None, title, _t(
                "標高データを受け取れませんでした。\nインターネットにつながっているか確かめて、少し待ってからもう一度押してください。\n\n" + str(e),
                "The elevations could not be downloaded.\nCheck the internet connection and try again in a moment.\n\n" + str(e)))
            return
        except Exception as e:
            if doc is not None:
                doc.abortTransaction()
            FreeCAD.Console.PrintError(f"MakeMapTerrain: {e}\n")
            QtWidgets.QMessageBox.critical(None, title, _t(f"地形を作れませんでした。\n{e}", f"The terrain could not be made.\n{e}"))
            return
        view = FreeCADGui.activeView()
        if view:
            view.viewIsometric()
            view.fitAll()
        unit, k = (" m", 0.001) if v["real"] else (" mm", 1.0)
        lines = [label, "",
                 _t(f"・大きさ: {size[0] * k:,.1f} × {size[1] * k:,.1f} × 高さ {size[2] * k:,.1f}{unit}",
                    f"- Size: {size[0] * k:,.1f} x {size[1] * k:,.1f} x {size[2] * k:,.1f}{unit} high"),
                 _t(f"・標高: {low:,.1f} ～ {high:,.1f} m", f"- Elevation: {low:,.1f} to {high:,.1f} m"),
                 _t(f"・使ったデータ: {data_names(terrain.used)}", f"- Data: {data_names(terrain.used)}")]
        if terrain.sea.any():
            part = 100.0 * terrain.sea.mean()
            lines.append(_t(f"・データのない所（{part:.0f}%）は、海として 0 m にしました",
                            f"- Areas without data ({part:.0f}%) are treated as sea at 0 m"))
        if not v["real"] and (high - low) * 1000.0 / v["scale"] * v["factor"] < 3.0:
            lines.append(_t("・起伏が 3 mm より小さく、平らに見えます。「高さの強調」を大きくすると、形がよく分かります",
                            "- The relief is less than 3 mm. Increase \"Height x\" to see it better"))
        lines += ["", _t("出典: ", "Source: ") + _t(CREDIT, CREDIT_EN),
                  _t("作った物を公開したり配ったりするときは、この出典を書いてください。\n使い方によっては国土地理院への申請が必要です。",
                     "Show this credit when you publish or share the model.\nSome uses require an application to the Authority.")]
        QtWidgets.QMessageBox.information(None, _t("できました", "Done"), "\n".join(lines))


FreeCADGui.addCommand("Construction_MakeMapTerrain", Tool_MakeMapTerrain())

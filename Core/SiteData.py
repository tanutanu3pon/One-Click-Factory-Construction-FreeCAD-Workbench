# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/SiteData.py
"""測量座標のデータ（LandXML・点群・PLATEAU）を図面に置く、共通の働き

点は (北 X, 東 Y, 高さ) の m で受け取り、図面では東を右、北を上にして mm で置く。
大きな座標のままだとメッシュの点が丸められるので、ふつうは原点の近くに寄せ、もとの位置を ORIGIN に書き残す。
"""
import math

import FreeCAD
import FreeCADGui
import Mesh
import numpy as np

from Core.ElevationTiles import LocalPlane
from Core.Language import tr as _t
from Core.QtCompat import QtWidgets
from Core.Survey import ZONES

ORIGIN = "SurveyOrigin"                         # まとまり（グループ）に付ける、もとの位置（北・東・高さ、m）
MM = 1000.0


# ---------------------------------------------------------------- 緯度・経度と平面直角座標
def plane(zone, lat, lon):
    """緯度・経度（度。配列でもよい）→ 平面直角座標の (北, 東)"""
    east, north = LocalPlane(*ZONES[zone]).to_plane(np.asarray(lat, float), np.asarray(lon, float))
    return north * 0.9999, east * 0.9999


def globe(zone, north, east):
    """plane の逆"""
    return LocalPlane(*ZONES[zone]).to_globe(np.asarray(east, float) / 0.9999, np.asarray(north, float) / 0.9999)


# ---------------------------------------------------------------- 置く位置
def saved_origin(doc):
    """前に読み込んだ物の、もとの位置。なければ None"""
    for obj in reversed(list(getattr(doc, "Objects", []) or [])):
        spot = getattr(obj, ORIGIN, None)
        if spot is not None and hasattr(spot, "x"):
            return spot.x, spot.y, spot.z
    return None


def origin_of(obj):
    """物が入っているまとまりの、もとの位置（北, 東, 高さ）。なければ None"""
    seen, line = set(), [obj]
    while line:
        now = line.pop()
        if now is None or getattr(now, "Name", None) in seen:
            continue
        seen.add(getattr(now, "Name", None))
        spot = getattr(now, ORIGIN, None)
        if spot is not None and hasattr(spot, "x"):
            return spot.x, spot.y, spot.z
        line += list(getattr(now, "InList", []) or [])
    return None


class PlaceRow:
    """置く位置を選ぶ欄。dialog は KitDialog"""
    def __init__(self, dialog):
        self.last = saved_origin(FreeCAD.ActiveDocument) if FreeCAD.ActiveDocument else None
        names = [_t("原点の近くに寄せる（おすすめ）", "Near the origin (recommended)"), _t("座標のままの位置", "At the real coordinates")]
        if self.last:
            names.insert(0, _t("前に読み込んだ物と位置を合わせる", "Line up with the earlier import"))
        self.combo = dialog.combo(_t("置く位置:", "Place:"), names)
        self.low = dialog.check(_t("いちばん低い所を、高さ 0 にする", "Put the lowest point at height 0"))

    def way(self):
        """0 = 前と同じ、1 = 寄せる、2 = そのまま"""
        return self.combo.currentIndex() + (0 if self.last else 1)

    def status(self):
        self.low.setEnabled(self.way() == 1)
        if self.way() == 2:
            return [_t("原点から遠いと、面の点が 1 cm ほど丸められます。土量などの計算には、原点の近くに寄せるほうが正確です。",
                       "Far from the origin, surface points are rounded by about 1 cm. Placing it near the origin is more accurate.")]
        return []

    def origin(self, low):
        """low = いちばん小さい (北, 東, 高さ)。戻り値: 図面の原点にする位置"""
        if self.way() == 0:
            return self.last
        if self.way() == 2:
            return 0.0, 0.0, 0.0
        return float(math.floor(low[0])), float(math.floor(low[1])), float(math.floor(low[2] * 100) / 100) if self.low.isChecked() else 0.0


def spots(points, origin):
    """(北, 東, 高さ) m の表 → 図面の (x, y, z) mm の表"""
    p = np.asarray(points, float).reshape(-1, 3)
    return np.stack([p[:, 1] - origin[1], p[:, 0] - origin[0], p[:, 2] - origin[2]], 1) * MM


def vectors(points, origin):
    return [FreeCAD.Vector(*p) for p in spots(points, origin).tolist()]


# ---------------------------------------------------------------- 図面に足す
def new_group(doc, name, label, origin=None, parent=None):
    group = doc.addObject("App::DocumentObjectGroup", name)
    group.Label = label
    if origin is not None:
        group.addProperty("App::PropertyVector", ORIGIN, "Survey", "Real position of the drawing origin: north, east, height (m)")
        setattr(group, ORIGIN, FreeCAD.Vector(*origin))
    if parent is not None:
        parent.addObject(group)
    return group


def add_mesh(doc, group, name, label, points, triangles, origin, color, colors=None):
    """points は (北, 東, 高さ) m。colors は、三角形ごとの色の表（なくてもよい）"""
    obj = doc.addObject("Mesh::Feature", name)
    obj.Label = label
    obj.Mesh = Mesh.Mesh(([FreeCAD.Vector(*p) for p in spots(points, origin).tolist()], [tuple(t) for t in np.asarray(triangles).tolist()]))
    view = getattr(obj, "ViewObject", None)
    if view is not None:
        view.ShapeColor = color
        try:
            view.DisplayMode = "Shaded"
        except Exception:
            pass
    if colors is not None:
        obj.addProperty("App::PropertyColorList", "FaceColors", "Survey", "Color of each triangle")
        obj.FaceColors = [tuple(c) for c in np.asarray(colors).tolist()]
        try:
            if view is not None and obj.Mesh.CountFacets == len(colors):
                view.Coloring = True                # 三角形ごとの色で表示する
        except Exception as e:
            FreeCAD.Console.PrintWarning(f"SiteData: {e}\n")
    group.addObject(obj)
    return obj


def add_shape(doc, group, name, label, shape, color, wide=2, face=False, pick=True):
    obj = doc.addObject("Part::Feature", name)
    obj.Shape, obj.Label = shape, label
    view = getattr(obj, "ViewObject", None)
    if view is not None:
        view.LineColor = view.PointColor = color
        view.LineWidth, view.PointSize = wide, 5
        if face:
            view.ShapeColor, view.DisplayMode = color, "Shaded"
        if not pick:
            view.Selectable = False                 # 線や点をクリックするとき、じゃまにならないように
    group.addObject(obj)
    return obj


def show(top=False):
    view = FreeCADGui.activeView() if hasattr(FreeCADGui, "activeView") else None
    if view is not None:
        (view.viewTop if top else view.viewIsometric)()
        FreeCADGui.SendMsgToActiveView("ViewFit")


def done(title, lines):
    QtWidgets.QMessageBox.information(None, title, "\n".join(lines))


def failed(title, error):
    FreeCAD.Console.PrintError(f"{title}: {error}\n")
    QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(f"読み込めませんでした。\n{error}", f"Could not import.\n{error}"))


def origin_line(origin, low=None):
    """low = 読み込んだ物の位置。前の物に合わせたのに、とても遠いときは知らせる"""
    if low is not None and any(origin) and math.hypot(low[0] - origin[0], low[1] - origin[1]) > 5000:
        far = math.hypot(low[0] - origin[0], low[1] - origin[1]) / 1000
        return _t(f"・前に読み込んだ物から約 {far:,.0f} km 離れています。場所や座標系（系の番号、X と Y の順）が合っているか確かめてください",
                  f"- This is about {far:,.0f} km from the earlier import. Check the place, the coordinate zone, and the order of X and Y")
    if not any(origin):
        return _t("・座標のままの位置に置きました", "- Placed at the real coordinates")
    return _t(f"・図面の原点は、X {origin[0]:,.0f}　Y {origin[1]:,.0f}　高さ {origin[2]:,.2f} m です", f"- The drawing origin is N {origin[0]:,.0f}, E {origin[1]:,.0f}, height {origin[2]:,.2f} m")



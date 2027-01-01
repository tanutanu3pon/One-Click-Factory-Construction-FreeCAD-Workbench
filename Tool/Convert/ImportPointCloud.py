# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/ImportPointCloud.py
"""点群（LAS・LAZ・テキスト）を間引いて、地形の面か点として図面に読み込む"""
import math
import os

import FreeCAD
import FreeCADGui
import numpy as np

import Core.MakeKit as Kit
import Core.PointGrid as Grid
import Core.Progress as Progress
import Core.SiteData as Site
import Core.TerrainModel as TerrainModel
from Core.Language import tr as _t
from Core.PackageInstaller import ensure_packages
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.Undo import undo_step

TITLE = ("点群（LAS）を読み込む", "Import Point Cloud (LAS)")
MOST = 1_500_000                                # 作ってよい、ます目の数
HEAVY = 400_000


def open_cloud(path, step):
    return Grid.Cloud(path).scan(step)


def ask_file():
    path, _ = QtWidgets.QFileDialog.getOpenFileName(FreeCADGui.getMainWindow(), _t("点群のファイルを選ぶ", "Choose a point cloud file"), "", "Point cloud (*.las *.laz *.txt *.csv *.xyz *.LAS *.LAZ);;All Files (*)")
    if not path:
        return None
    for again in (True, False):
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t(*TITLE), initial_text=_t("点群を調べています...", "Scanning the point cloud..."))
                return open_cloud(path, lambda u: bar.update(int(95 * u))), os.path.splitext(os.path.basename(path))[0]
        except Grid.CloudError as e:
            if e.reason == "need_laz" and again:        # 圧縮されたファイルを開くための部品
                if ensure_packages([("laspy", "laspy", "laspy"), ("lazrs", "lazrs", "lazrs")]):
                    continue
                return None
            text = {"need_laz": _t("圧縮された点群（LAZ）を開けませんでした。\nCloudCompare などの無料のソフトで LAS に直すと読み込めます。", "The compressed file (LAZ) could not be opened.\nConvert it to LAS with a free program such as CloudCompare."),
                    "empty": _t("点が入っていません。", "The file has no points."),
                    "text": _t("座標（X, Y, 高さ）の並んだ行が見つかりませんでした。", "No rows of coordinates (X, Y, height) were found.")}.get(e.reason, _t("点群（LAS）のファイルとして読めませんでした。", "The file could not be read as a LAS point cloud."))
        except Exception as e:
            FreeCAD.Console.PrintError(f"ImportPointCloud: {e}\n")
            text = _t(f"ファイルを読めませんでした。\n{e}", f"The file could not be read.\n{e}")
        QtWidgets.QMessageBox.warning(FreeCADGui.getMainWindow(), _t(*TITLE), text)
        return None


def nice(v):
    """切りのよい数に切り上げる"""
    base = 10.0 ** math.floor(math.log10(v))
    return next(round(base * k, 6) for k in (1, 2, 2.5, 5, 10) if base * k >= v * 0.999)


def add_points(doc, group, label, points, colors, origin):
    import Points
    cloud = Points.Points([FreeCAD.Vector(*p) for p in Site.spots(points, origin).tolist()])
    obj = doc.addObject("Points::Feature", "PointCloud")
    obj.Label, obj.Points = label, cloud
    view = getattr(obj, "ViewObject", None)
    if colors is not None:
        try:
            obj.addProperty("App::PropertyColorList", "Color", "Points", "Color of each point")
            obj.Color = [tuple(c) for c in colors.tolist()]
            if view is not None:
                view.DisplayMode = "Color"
        except Exception as e:                      # 色が付けられなくても、点は残す
            FreeCAD.Console.PrintWarning(f"ImportPointCloud: {e}\n")
    if view is not None:
        view.PointSize = 2
    group.addObject(obj)
    return obj


def make(cloud, v, step):
    """ます目の高さを作る。戻り値: Field"""
    field = Grid.raster(cloud, v["box"], v["cell"], v["way"], v["ground"], lambda u: step(5 + 55 * u))
    if v["way"] != Grid.HIGHEST:
        field.z = Grid.drop_pits(field.z)
    step(65)
    if v["clean"] and v["way"] != Grid.HIGHEST:
        field.z = Grid.bare(field.z, v["cell"], v["size"])
        step(75)
    if v["way"] != Grid.HIGHEST:
        field.level()
    field.z = Grid.fill(field.z, int(math.ceil(v["gap"] / v["cell"] / 2)))
    step(80)
    return field


class PointCloudDialog(Kit.KitDialog):
    PICTURE = (440, 400)

    def __init__(self, cloud=None, title="", parent=None):
        super(PointCloudDialog, self).__init__(_t(*TITLE), parent)
        self.cloud, self.title, self.image = cloud, title, None
        self.btn_make.setText(_t("読み込む", "Import"))
        c = cloud
        self.combo_make = self.combo(_t("作る物:", "Make:"), [_t("地形の面（土量や道路に使える）", "Ground surface (for earthwork and roads)"), _t("間引いた点", "Thinned points"), _t("面と点の両方", "Both")])
        size = float((c.high - c.low)[:2].max())
        self.spin_cell = self.spin(_t("ます目の大きさ:", "Grid size:"), min(100.0, max(0.05, nice(max(size / 300, 1.3 * c.spacing())))), 0.02, 100, 0.1, " m", 2)
        self.combo_way = self.combo(_t("ます目の中で使う点:", "Point used in each cell:"), [_t("いちばん低い点（地面向き）", "Lowest (for ground)"), _t("平均", "Average"), _t("いちばん高い点（屋根や木の上）", "Highest (roofs and treetops)")], 1 if c.classes.get(2, 0.0) > 0.05 else 0)
        share = c.classes.get(2, 0.0)
        self.chk_ground = self.check(_t(f"「地面」と分類された点だけを使う（全体の約{100 * share:.0f}％）", f"Use only points classified as ground (about {100 * share:.0f}%)"), share > 0.05)
        self.chk_ground.setEnabled(share > 0)
        self.chk_clean = self.check(_t("木や建物をなるべく取り除く（おおまか）", "Remove trees and buildings where possible (rough)"), share <= 0.05)
        self.spin_size = self.spin(_t("取り除く物の幅:", "Width of things to remove:"), 20, 1, 200, 5, " m", 0)
        self.spin_gap = self.spin(_t("うめる穴の幅:", "Fill holes up to:"), max(20.0, 3 * self.spin_cell.value()), 0, 500, 5, " m", 0)
        self.combo_color = self.combo(_t("面の色:", "Surface color:"), [_t("高さの色", "By height"), _t("点群の写真の色", "Colors of the point cloud")], 1 if c.colored else 0)
        self.combo_color.setEnabled(c.colored)
        self.heading(_t("読む範囲", "Area"))
        self.combo_area = self.combo(_t("範囲:", "Area:"), [_t("全体", "Everything"), _t("一部（四角）", "Part (square)")])
        self.spin_x = self.spin(_t("中心の位置（左から）:", "Center from the left:"), 50, 0, 100, 5, " %", 0)
        self.spin_y = self.spin(_t("中心の位置（下から）:", "Center from the bottom:"), 50, 0, 100, 5, " %", 0)
        self.spin_wide = self.spin(_t("一辺の長さ:", "Side length:"), max(1.0, round(size / 2)), 1, 100000, 10, " m", 0)
        self.chk_swap = self.check(_t("X と Y を入れ替える（1列目が北のファイル）", "Swap X and Y (when the first column is north)"))
        self.place = Site.PlaceRow(self)
        self.start()

    def box(self):
        low, high = (v[[1, 0, 2]] if self.chk_swap.isChecked() else v for v in (self.cloud.low, self.cloud.high))
        if self.combo_area.currentIndex() == 0:
            return float(low[0]), float(low[1]), float(high[0]) + 1e-3, float(high[1]) + 1e-3
        x, y = low[0] + (high[0] - low[0]) * self.spin_x.value() / 100, low[1] + (high[1] - low[1]) * self.spin_y.value() / 100
        r = self.spin_wide.value() / 2
        return float(max(low[0], x - r)), float(max(low[1], y - r)), float(min(high[0], x + r)) + 1e-3, float(min(high[1], y + r)) + 1e-3

    def values(self):
        return {"make": self.combo_make.currentIndex(), "cell": self.spin_cell.value(), "way": self.combo_way.currentIndex(), "ground": self.chk_ground.isEnabled() and self.chk_ground.isChecked(), "clean": self.chk_clean.isChecked(),
                "size": self.spin_size.value(), "gap": self.spin_gap.value(), "photo": self.combo_color.currentIndex() == 1 and self.cloud.colored, "swap": self.chk_swap.isChecked(), "box": self.box()}

    def status(self):
        c, v = self.cloud, self.values()
        part = self.combo_area.currentIndex() == 1
        for w in (self.spin_x, self.spin_y, self.spin_wide):
            w.setEnabled(part)
        self.chk_clean.setEnabled(v["way"] != Grid.HIGHEST)
        self.spin_size.setEnabled(v["clean"] and v["way"] != Grid.HIGHEST)
        b = v["box"]
        wide, deep = b[2] - b[0], b[3] - b[1]
        cells = math.ceil(wide / v["cell"]) * math.ceil(deep / v["cell"])
        lines = [f"<b>{self.title}</b>", _t(f"点の数 {c.count:,}・点の間隔 約{c.spacing():.2f} m", f"{c.count:,} points, about {c.spacing():.2f} m apart"),
                 _t(f"読む範囲 {wide:,.0f} × {deep:,.0f} m・高さ {c.low[2]:,.1f}～{c.high[2]:,.1f} m", f"Area {wide:,.0f} x {deep:,.0f} m, height {c.low[2]:,.1f} to {c.high[2]:,.1f} m"),
                 "<b>" + _t(f"ます目 {cells:,} 個（三角形は最大 {2 * cells:,}）", f"{cells:,} cells (up to {2 * cells:,} triangles)") + "</b>"]
        notes = self.place.status()
        if cells > MOST:
            return lines, notes + ["<b>" + _t("ます目が多すぎます。ます目を大きくするか、範囲をせまくしてください。", "Too many cells. Use a larger grid or a smaller area.") + "</b>"], False
        if wide < 2 * v["cell"] or deep < 2 * v["cell"]:
            return lines, notes + [_t("範囲がせますぎます。", "The area is too small.")], False
        if cells > HEAVY:
            notes.append(_t("三角形が多いので、作るのに時間がかかり、画面の動きも重くなります。", "Many triangles: this takes time and may slow down the view."))
        if v["cell"] < 0.9 * c.spacing():
            notes.append(_t("ます目が点の間隔より細かいので、すき間は、まわりの高さでうめます。", "The grid is finer than the point spacing, so gaps are filled from the surroundings."))
        if v["clean"] and v["way"] != Grid.HIGHEST:
            notes.append(_t("木や建物は、形から見分けて取り除きます。急ながけや橋も削ることがあるので、できた面を確かめてください。", "Trees and buildings are found from their shape. Cliffs and bridges may also be cut, so check the result."))
        return lines, notes, True

    def _photo(self):
        """見本の点を、上から見た絵にする"""
        c = self.cloud
        p = c.sample[:, [1, 0, 2]] if self.chk_swap.isChecked() else c.sample
        low, high = p[:, :2].min(0), p[:, :2].max(0)
        size = np.maximum(high - low, 1e-6)
        k = 230 / size.max()
        cols, rows = (max(2, int(s * k) + 1) for s in size)
        at = (np.minimum(((p[:, 1] - low[1]) * k).astype(int), rows - 1)) * cols + np.minimum(((p[:, 0] - low[0]) * k).astype(int), cols - 1)
        n = np.bincount(at, minlength=rows * cols)
        if c.colored:
            shade = np.stack([np.bincount(at, c.shade[:, i], rows * cols) for i in range(3)], 1) / np.maximum(n, 1)[:, None] / c.full
        else:
            z = np.bincount(at, p[:, 2], rows * cols) / np.maximum(n, 1)
            a, b = np.percentile(p[:, 2], (2, 98))
            u = np.clip((z - a) / max(b - a, 1e-6), 0, 1)
            stops = [s for s, _c in TerrainModel.RAMP]
            shade = np.stack([np.interp(u, stops, [q[i] for _s, q in TerrainModel.RAMP]) for i in range(3)], 1)
        shade = np.where(n[:, None] > 0, shade, 1.0).reshape(rows, cols, 3)[::-1]
        raw = (np.clip(shade, 0, 1) * 255).astype(np.uint8).tobytes()
        return QtGui.QImage(raw, cols, rows, 3 * cols, QtGui.QImage.Format_RGB888).copy(), low, low + np.array([cols, rows]) / k

    def paint(self, painter, width, height):
        key = self.chk_swap.isChecked()
        if self.image is None or self.image[0] != key:
            self.image = (key, *self._photo())
        _key, image, low, high = self.image
        place, _k = Kit.fit([low.tolist(), high.tolist()], width, height)
        a, b = place((float(low[0]), float(high[1]))), place((float(high[0]), float(low[1])))
        painter.drawImage(QtCore.QRectF(a, b), image)
        v = self.box()
        Kit.polyline(painter, place, Kit.box(*v) + [(v[0], v[1])], (215, 30, 35), 2)


class Tool_ImportPointCloud:
    def GetResources(self):
        return {"Pixmap": Kit.icon(__file__, "import_las.png"), "MenuText": "点群（LAS）を読み込む",
                "ToolTip": "ドローンやレーザー測量の点群（LAS・LAZ・テキスト）を間引いて、地形の面にします。木や建物をおおまかに取り除き、土量の計算に使えます"}

    def Activated(self):
        found = ask_file()
        if not found:
            return
        cloud, title = found
        dlg = PointCloudDialog(cloud, title, FreeCADGui.getMainWindow())
        if not dlg.run():
            return
        v = dlg.values()
        cloud.swap = v["swap"]
        doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("PointCloud")
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t(*TITLE), initial_text=_t("点群を読んでいます...", "Reading the points..."))
                field = make(cloud, v, lambda n: bar.update(int(n)))
                points = field.points()
                good = np.isfinite(points[:, 2])
                if not good.any():
                    raise ValueError(_t("使える点が残りませんでした。設定を変えてみてください。", "No usable points were left. Try different settings."))
                origin = dlg.place.origin(points[good].min(0))
                photo = field.color if v["photo"] else None
                bar.update(82, _t("図面に入れています...", "Adding it to the drawing..."))
                with undo_step(doc, "Import Point Cloud"):
                    group = Site.new_group(doc, "PointCloudGroup", _t(f"点群 {title}", f"Point cloud {title}"), origin)
                    faces = np.zeros((0, 3), int)
                    if v["make"] != 1:
                        spots, faces, paint = Grid.surface(field, photo)
                        if not len(faces):
                            raise ValueError(_t("面を張れませんでした。ます目を大きくしてください。", "No surface could be made. Use a larger grid."))
                        if paint is None:
                            paint = TerrainModel.paint(spots[:, 2], np.zeros(len(spots), bool), faces, len(faces))
                        Site.add_mesh(doc, group, "PointCloudSurface", _t(f"地形 {title}", f"Ground {title}"), spots, faces, origin, TerrainModel.RAMP[1][1], paint)
                    if v["make"] != 0:
                        add_points(doc, group, _t(f"点 {title}", f"Points {title}"), points[good], photo.reshape(-1, 3)[good] if photo is not None and np.isfinite(photo.reshape(-1, 3)[good]).all() else None, origin)
                    doc.recompute()
        except Grid.CloudError:
            Site.failed("ImportPointCloud", _t("この範囲には、使える点がありませんでした。", "There are no usable points in this area."))
            return
        except Exception as e:
            Site.failed("ImportPointCloud", e)
            return
        Site.show()
        z = points[good][:, 2]
        lines = [title, "", _t(f"・高さ: {z.min():,.2f} ～ {z.max():,.2f} m", f"- Height: {z.min():,.2f} to {z.max():,.2f} m")]
        if len(faces):
            lines.append(_t(f"・三角形: {len(faces):,}（広さ {len(faces) * v['cell'] ** 2 / 2:,.0f} m2）", f"- Triangles: {len(faces):,} (area {len(faces) * v['cell'] ** 2 / 2:,.0f} m2)"))
        lines += [Site.origin_line(origin, points[good].min(0)), "", _t("高さは、ます目ごとに1点にまとめています。出来形の検査などには使わないでください。", "Heights are reduced to one point per cell. Do not use them for official inspection.")]
        Site.done(_t("読み込みました", "Imported"), lines)


FreeCADGui.addCommand("Ring_ImportPointCloud", Tool_ImportPointCloud())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/ImportSIMA.py
"""測量データ（SIMA）の点・画地・路線を、図面に読み込む"""
import math
import os

import FreeCAD
import FreeCADGui
import Part

import Core.Progress as Progress
import Core.SimaFile as SimaFile
import Core.SiteData as Site
from Core.Controller import TranslatedDialog
from Core.Language import tr as _t
from Core.QtCompat import QtWidgets
from Core.TextShape import Writer
from Core.Undo import undo_step

MAX_SINGLE = 1500               # これより点が多いときは、1つの物にまとめる
FILTER = "SIMA (*.sim *.SIM);;All Files (*)"


def ask_file(parent=None):
    """SIMAのファイルを選んで読む。戻り値: (データ, ファイルの名前) か None"""
    path, _ = QtWidgets.QFileDialog.getOpenFileName(parent, _t("SIMAのファイルを選ぶ", "Choose a SIMA file"), "", FILTER)
    if not path:
        return None
    try:
        return SimaFile.read_file(path), os.path.splitext(os.path.basename(path))[0]
    except SimaFile.SimaError:
        text = _t("座標（A01 の行）が見つかりませんでした。\nSIMAの座標データか、画地データの入ったファイルを選んでください。",
                  "No coordinates (A01 records) were found.\nChoose a SIMA file that holds coordinates.")
    except Exception as e:
        FreeCAD.Console.PrintError(f"ImportSIMA: {e}\n")
        text = _t(f"ファイルを読めませんでした。\n{e}", f"The file could not be read.\n{e}")
    QtWidgets.QMessageBox.warning(parent, _t("SIMAを読み込む", "Import SIMA"), text)
    return None


def notes(data):
    """読んだ内容の説明と、注意"""
    high = sum(p[3] is not None for p in data.points)
    out = [_t(f"点: {len(data.points):,}（標高あり {high:,}）　画地: {len(data.lots):,}　路線: {len(data.routes):,}",
              f"Points: {len(data.points):,} ({high:,} with elevation), lots: {len(data.lots):,}, routes: {len(data.routes):,}")]
    if data.missing:
        out.append(_t(f"座標のない点を指している所が {data.missing} か所あり、飛ばしました。", f"{data.missing} reference(s) to missing points were skipped."))
    if data.curved:
        out.append(_t("路線に曲線の区間があります。点と点をまっすぐ結ぶので、曲線の途中は少しずれます。", "Curved route sections are drawn as straight lines between points."))
    if data.sections:
        out.append(_t("縦断・横断の成果は読みません。", "Longitudinal and cross section records are not imported."))
    return out


def draw(doc, data, title, v):
    """点・画地・路線を図面に描く。v = 単位・点名・高さなどの設定。戻り値: まとまり（グループ）"""
    k = v["scale"]
    north, east, down = v["move"]

    def _v(i):
        _n, x, y, z = data.points[i]
        return FreeCAD.Vector((y - east) * k, (x - north) * k, (down if z is None else z) * k - down * k if v["height"] else 0.0)

    top = doc.addObject("App::DocumentObjectGroup", "SIMA")
    top.Label = f"SIMA {title}"
    if k == Site.MM:                                # 次に読み込む LandXML や点群を、同じ位置に合わせるため
        top.addProperty("App::PropertyVector", Site.ORIGIN, "Survey", "Real position of the drawing origin: north, east, height (m)")
        setattr(top, Site.ORIGIN, FreeCAD.Vector(*v["move"]))

    def _group(label):
        group = doc.addObject("App::DocumentObjectGroup", "SimaGroup")
        group.Label = label
        top.addObject(group)
        return group

    def _add(group, name, label, shape, color, wide=2, face=False):
        obj = doc.addObject("Part::Feature", name)
        obj.Shape, obj.Label = shape, label
        view = getattr(obj, "ViewObject", None)
        if view is not None:
            view.LineColor = view.PointColor = color
            view.LineWidth, view.PointSize = wide, 6
            if face:
                view.ShapeColor, view.DisplayMode = color, "Shaded"
        group.addObject(obj)
        return obj

    if v["points"]:
        group = _group(_t("点", "Points"))
        if len(data.points) <= MAX_SINGLE:
            for i, p in enumerate(data.points):
                _add(group, "SimaPoint", p[0], Part.Vertex(_v(i)), (0.86, 0.10, 0.12))
        else:
            _add(group, "SimaPoint", _t(f"{len(data.points):,} 点", f"{len(data.points):,} points"),
                 Part.makeCompound([Part.Vertex(_v(i)) for i in range(len(data.points))]), (0.86, 0.10, 0.12))
    if v["names"]:
        pen, shapes = Writer(v["text"] * k), []
        for i, p in enumerate(data.points):
            spot = _v(i)
            shapes += pen.write(p[0], spot.x + v["text"] * k * 0.35, spot.y + v["text"] * k * 0.35, spot.z)
        if shapes:
            obj = _add(top, "SimaNames", _t("点名", "Point names"), Part.makeCompound(shapes), (0.15, 0.15, 0.18), 1, True)
            if getattr(obj, "ViewObject", None) is not None:
                obj.ViewObject.Selectable = False       # 点をクリックするとき、じゃまにならないように
    for on, items, label, name, color, closed in (
            (v["lots"], [(n, m) for n, m in data.lots], _t("画地", "Lots"), "SimaLot", (0.0, 0.35, 0.80), True),
            (v["routes"], [(n, m) for n, m, _a in data.routes], _t("路線", "Routes"), "SimaRoute", (0.0, 0.52, 0.25), False)):
        if on and items:
            group = _group(label)
            for text, members in items:
                spots = [_v(i) for i in members]
                spots = [p for n, p in enumerate(spots) if n == 0 or (p - spots[n - 1]).Length > 1e-6]
                if len(spots) > 1:
                    _add(group, name, text, Part.makePolygon(spots + spots[:1] if closed else spots), color, 3)
    return top


class SimaDialog(TranslatedDialog):
    def __init__(self, data, title, parent=None):
        super(SimaDialog, self).__init__(parent)
        self.data = data
        self.setWindowTitle(_t("SIMAを読み込む", "Import SIMA"))
        self.resize(520, 420)
        layout = QtWidgets.QVBoxLayout(self)
        first = f"<b>{title}</b>" + (f"（{data.name}）" if data.name else "")
        layout.addWidget(QtWidgets.QLabel("<br>".join([first] + notes(data))))
        self.boxes = {}
        for key, text, on in (("points", _t("点を描く", "Draw the points"), True), ("names", _t("点名を書く", "Write the point names"), len(data.points) <= MAX_SINGLE),
                              ("lots", _t("画地（区画）の線を描く", "Draw the lots"), bool(data.lots)), ("routes", _t("路線の線を描く", "Draw the routes"), bool(data.routes)),
                              ("height", _t("標高を付ける（立体に置く）", "Use elevations (3D)"), False)):
            box = QtWidgets.QCheckBox(text)
            box.setChecked(on)
            box.setEnabled(on or key in ("names", "height"))
            layout.addWidget(box)
            self.boxes[key] = box
        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        size = max(max(p[a] for p in data.points) - min(p[a] for p in data.points) for a in (1, 2))
        self.spin_text = QtWidgets.QDoubleSpinBox()
        self.spin_text.setDecimals(2)
        self.spin_text.setRange(0.05, 100.0)
        self.spin_text.setSingleStep(0.1)
        self.spin_text.setValue(min(100.0, max(0.1, round(size / 80, 1))))
        self.spin_text.setSuffix(" m")
        form.addRow(_t("点名の高さ:", "Name height:"), self.spin_text)
        self.combo_unit = QtWidgets.QComboBox()
        self.combo_unit.addItems([_t("1 = 1 mm（FreeCADのふつうの図面）", "1 = 1 mm (normal FreeCAD drawing)"), "1 = 1 m"])
        form.addRow(_t("図面の単位:", "Drawing unit:"), self.combo_unit)
        self.combo_place = QtWidgets.QComboBox()
        self.combo_place.addItems([_t("座標のままの位置（測量の計算に使うとき）", "At the real coordinates (for survey tools)"),
                                   _t("左下の点を原点に寄せる（形だけ使うとき）", "Move the lower left to the origin")])
        self.last = Site.saved_origin(FreeCAD.ActiveDocument) if FreeCAD.ActiveDocument else None
        if self.last:
            self.combo_place.addItem(_t("前に読み込んだ物と位置を合わせる", "Line up with the earlier import"))
            self.combo_place.setCurrentIndex(2)
        form.addRow(_t("置く位置:", "Place:"), self.combo_place)
        layout.addWidget(QtWidgets.QLabel(_t(
            "X（北）を上、Y（東）を右にして描きます。<br>読み込んだ点は、「光波測距儀の距離と夾角の計算」や「現場の面積を計算」で、<br>そのままクリックして使えます（座標のままの位置に置いたとき）。",
            "North is up and east is right. The points can be clicked directly in the total station<br>and area tools when placed at the real coordinates.")))
        layout.addStretch(1)
        row = QtWidgets.QHBoxLayout()
        layout.addLayout(row)
        for text, slot, wide, bold in ((_t("読み込む", "Import"), self.accept, 2, True), (_t("キャンセル", "Cancel"), self.reject, 1, False)):
            button = QtWidgets.QPushButton(text)
            button.setStyleSheet("font-weight: bold; padding: 8px;" if bold else "padding: 8px;")
            button.clicked.connect(slot)
            row.addWidget(button, wide)

    def get_values(self):
        v = {key: box.isChecked() for key, box in self.boxes.items()}
        way = self.combo_place.currentIndex()
        near = (math.floor(min(p[1] for p in self.data.points)), math.floor(min(p[2] for p in self.data.points)), 0.0)
        v.update(text=self.spin_text.value(), scale=1000.0 if self.combo_unit.currentIndex() == 0 else 1.0,
                 move=self.last if way == 2 else near if way == 1 else (0.0, 0.0, 0.0))
        return v


# ---------------------------------------------------------------- コマンド
class Tool_ImportSIMA:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "import_sima.png").replace("\\", "/"),
            "MenuText": "SIMA（測量データ）を読み込む",
            "ToolTip": "測量データ（.sim）の点・点名・画地・路線を図面に描きます。測量や面積の計算に、そのまま使えます",
        }

    def Activated(self):
        found = ask_file(FreeCADGui.getMainWindow())
        if not found:
            return
        data, title = found
        dlg = SimaDialog(data, title, FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted:
            return
        v = dlg.get_values()
        doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("SIMA")
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("SIMAを読み込む", "Import SIMA"), initial_text=_t("点と線を描いています...", "Drawing the points and lines..."))
                with undo_step(doc, "Import SIMA"):
                    top = draw(doc, data, title, v)
                    if any(v["move"]):
                        top.Label += _t(f"（X {v['move'][0]:,.0f} Y {v['move'][1]:,.0f} を原点に）", f" (origin at N {v['move'][0]:,.0f}, E {v['move'][1]:,.0f})")
                    bar.update(90)
                    doc.recompute()
        except Exception as e:
            FreeCAD.Console.PrintError(f"ImportSIMA: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(f"読み込めませんでした。\n{e}", f"Could not import.\n{e}"))
            return
        view = FreeCADGui.activeView() if hasattr(FreeCADGui, "activeView") else None
        if view is not None and hasattr(view, "viewTop"):
            view.viewTop()
            FreeCADGui.SendMsgToActiveView("ViewFit")


FreeCADGui.addCommand("Ring_ImportSIMA", Tool_ImportSIMA())

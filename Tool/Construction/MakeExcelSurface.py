# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/MakeExcelSurface.py
import csv
import io
import math
import os
import posixpath
import re
import zipfile
import xml.etree.ElementTree as ET

import FreeCAD
import FreeCADGui
import Mesh

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
import Core.SimaFile as SimaFile
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language, tr as _t
from Core.PackageInstaller import ensure_packages

_NS_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_NS_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_NS_PKG = "{http://schemas.openxmlformats.org/package/2006/relationships}"


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


# ----------------------------------------------------------------------
# ファイル読み込み（どちらも (行番号, [A列, B列, C列]) を順に返す）
# ----------------------------------------------------------------------
def _column_index(cell_ref):
    """セル番地 'C12' から列番号（A=0, B=1, C=2...）を求める"""
    m = re.match(r"[A-Za-z]+", cell_ref or "")
    if not m:
        return None
    idx = 0
    for ch in m.group(0).upper():
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def _first_sheet_path(z):
    """ブックの先頭シートのファイル名を調べる"""
    names = set(z.namelist())
    try:
        sheet = ET.fromstring(z.read("xl/workbook.xml")).find(f"{_NS_MAIN}sheets/{_NS_MAIN}sheet")
        rel_id = sheet.get(f"{_NS_REL}id")
        for rel in ET.fromstring(z.read("xl/_rels/workbook.xml.rels")).iter(f"{_NS_PKG}Relationship"):
            if rel.get("Id") == rel_id:
                target = rel.get("Target", "")
                path = target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/" + target)
                if path in names:
                    return path
    except Exception:
        pass
    if "xl/worksheets/sheet1.xml" in names:
        return "xl/worksheets/sheet1.xml"
    raise ValueError("ワークシートが見つかりません。 / No worksheet was found.")


def _read_xlsx_rows(file_path, wide=3):
    """空欄のセルは保存されないため、セル番地から列を特定して読み込む"""
    rows = []
    with zipfile.ZipFile(file_path, "r") as z:
        strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(f"{_NS_MAIN}si"):
                # 書式付き文字列は複数の要素に分かれている（ふりがな rPh は除く）
                parts = [t.text or "" for t in si.findall(f"{_NS_MAIN}t")]
                parts += [t.text or "" for t in si.findall(f"{_NS_MAIN}r/{_NS_MAIN}t")]
                strings.append("".join(parts))

        with z.open(_first_sheet_path(z)) as f:
            row_no = 0
            for _, row in ET.iterparse(f, events=("end",)):
                if row.tag != f"{_NS_MAIN}row":
                    continue
                row_no = int(row.get("r") or row_no + 1)
                vals = [""] * wide
                next_col = 0
                for c in row.findall(f"{_NS_MAIN}c"):
                    col = _column_index(c.get("r"))
                    if col is None:
                        col = next_col
                    next_col = col + 1
                    if col >= wide:
                        continue
                    if c.get("t") == "inlineStr":
                        vals[col] = "".join(t.text or "" for t in c.iter(f"{_NS_MAIN}t"))
                        continue
                    v = c.find(f"{_NS_MAIN}v")
                    text = v.text if v is not None and v.text is not None else ""
                    if c.get("t") == "s" and text:
                        idx = int(text)
                        text = strings[idx] if 0 <= idx < len(strings) else ""
                    vals[col] = text
                rows.append((row_no, vals))
                row.clear()
    return rows


def _decode_text(raw):
    """UTF-8 / Shift-JIS / UTF-16 の順に文字コードを判定する"""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    for enc in ("utf-8-sig", "cp932"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    # 座標は半角数字なので、読めない見出し文字があっても続行できる
    return raw.decode("cp932", errors="replace")


def _read_text_rows(file_path):
    """CSV・TXT（カンマ、タブ、セミコロン、空白区切り）を読み込む"""
    with open(file_path, "rb") as f:
        text = _decode_text(f.read())

    sample = "\n".join(text.splitlines()[:50])
    delimiter = next((d for d in (",", "\t", ";") if d in sample), None)

    rows = []
    if delimiter:
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
        for cells in reader:
            rows.append((reader.line_num, (cells + ["", "", ""])[:3]))
    else:
        for no, line in enumerate(text.splitlines(), start=1):
            rows.append((no, (line.split() + ["", "", ""])[:3]))
    return rows


def read_rows(file_path, wide=3):
    """エクセルの左から wide 列を、行ごとの一覧で返す（ほかのツールからも使う）"""
    return [cells for _, cells in _read_xlsx_rows(file_path, wide)]


def _to_number(text):
    """'1,234.5' や全角数字も数値にする。数値でなければ None"""
    s = str(text).strip().replace(",", "").replace("，", "").replace("－", "-").replace("−", "-")
    if not s:
        return None
    try:
        v = float(s.replace("．", "."))
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def load_points(file_path):
    """
    (A, B, C) の数値リストと、読み飛ばした行番号のリストを返す。
    1つ目のデータより前にある見出し行と、完全な空行は、読み飛ばしに数えない。
    """
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".xls":
        raise ValueError(
            "旧形式の .xls は読み込めません。.xlsx または .csv で保存し直してください。\n"
            "The old .xls format is not supported. Please save it as .xlsx or .csv."
        )
    if ext == ".sim":                           # 測量データ（SIMA）。標高のない点は使えない
        data = SimaFile.read_file(file_path)
        return [p[1:] for p in data.points if p[3] is not None], [i for i, p in enumerate(data.points, 1) if p[3] is None]
    rows = _read_xlsx_rows(file_path) if ext in (".xlsx", ".xlsm") else _read_text_rows(file_path)

    points, skipped = [], []
    for row_no, cells in rows:
        nums = [_to_number(c) for c in cells]
        if all(n is not None for n in nums):
            points.append(tuple(nums))
        elif any(str(c).strip() for c in cells):
            has_number = any(n is not None for n in nums)
            if points or has_number:
                skipped.append(row_no)
    return points, skipped


# ----------------------------------------------------------------------
# 三角網の作成
# ----------------------------------------------------------------------
def build_terrain_tin(xyz, max_gap=0.0):
    """
    点群 (Nx3) から三角網を作り、(三角形の頂点番号, 使用した最大点間隔) を返す。
    外周側から max_gap より長い辺を持つ三角形を取り除き、凹んだ部分に面を張らない。
    内側の三角形は、点間隔が広くても取り除かない。0 の場合は辺の長さの中央値の4倍。
    """
    import numpy as np
    from scipy.spatial import Delaunay

    xy = xyz[:, :2] - xyz[:, :2].mean(axis=0)
    tri = Delaunay(xy).simplices.astype(np.int64)

    # 面の向きを上向き（反時計回り）にそろえ、つぶれた三角形を除く
    a, b, c = xy[tri[:, 0]], xy[tri[:, 1]], xy[tri[:, 2]]
    area2 = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    tri[area2 < 0] = tri[area2 < 0][:, [0, 2, 1]]
    tri = tri[np.abs(area2) > 1e-9 * max(1e-12, float(np.abs(area2).max()))]
    n_tri = len(tri)

    edges = np.sort(np.vstack((tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]])), axis=1)
    keys = edges[:, 0] * len(xyz) + edges[:, 1]
    uniq, first_idx, edge_id = np.unique(keys, return_index=True, return_inverse=True)
    edge_id = edge_id.reshape(-1)
    ue = edges[first_idx]
    edge_len = np.hypot(*(xy[ue[:, 0]] - xy[ue[:, 1]]).T)

    gap = float(max_gap) if max_gap > 0.0 else float(np.median(edge_len)) * 4.0
    is_long = edge_len > gap
    tri_edges = edge_id.reshape(3, n_tri).T

    alive = np.ones(n_tri, dtype=bool)
    while True:
        counts = np.bincount(tri_edges[alive].ravel(), minlength=len(uniq))
        kill = alive & ((counts == 1) & is_long)[tri_edges].any(axis=1)
        if not kill.any():
            break
        alive &= ~kill
    return tri[alive], gap


# ----------------------------------------------------------------------
# 設定ダイアログ
# ----------------------------------------------------------------------
class ExcelSurfaceDialog(TranslatedDialog):
    def __init__(self, file_path, points, skipped, parent=None):
        super(ExcelSurfaceDialog, self).__init__(parent)
        is_en = (get_language() == "English")
        self.setWindowTitle(_t("座標からサーフェスを作成", "Create Surface from Coordinates"))
        self.resize(480, 280)
        layout = QtWidgets.QFormLayout(self)

        spans = [
            f"{name}: {min(p[i] for p in points):,.3f} ～ {max(p[i] for p in points):,.3f}"
            for i, name in enumerate("ABC")
        ]
        info = [os.path.basename(file_path)]
        info.append(_t(f"{len(points):,} 点", f"{len(points):,} points"))
        info += spans
        if skipped:
            info.append(_t(f"読み飛ばした行: {len(skipped)} 行", f"Skipped rows: {len(skipped)}"))
        lbl = QtWidgets.QLabel("\n".join(info))
        lbl.setWordWrap(True)
        layout.addRow(_t("データ:", "Data:"), lbl)

        self.combo_unit = QtWidgets.QComboBox()
        self.combo_unit.addItems(
            ["Meters (survey data)", "Millimeters (CAD data)"]
            if is_en
            else ["メートル (測量・土木データ)", "ミリメートル (CADデータ)"]
        )
        layout.addRow(_t("座標の単位:", "Unit:"), self.combo_unit)

        self.combo_axis = QtWidgets.QComboBox()
        self.combo_axis.addItems(
            ["A = X (east/right), B = Y (north/up)", "A = X (north), B = Y (east) - Japanese survey"]
            if is_en
            else ["A列=横(東)・B列=縦(北)  数学座標・CAD", "A列=X(北)・B列=Y(東)  測量座標・平面直角座標"]
        )
        layout.addRow(_t("座標軸の向き:", "Axes:"), self.combo_axis)

        if file_path.lower().endswith(".sim"):          # SIMA は、いつも測量座標で m
            self.combo_axis.setCurrentIndex(1)
            self.combo_axis.setEnabled(False)
            self.combo_unit.setEnabled(False)

        self.spin_gap = QtWidgets.QDoubleSpinBox()
        self.spin_gap.setRange(0.0, 1000.0)
        self.spin_gap.setDecimals(2)
        self.spin_gap.setSingleStep(1.0)
        self.spin_gap.setValue(0.0)
        self.spin_gap.setSuffix(_t(" m (0 = 自動)", " m (0 = auto)"))
        self.spin_gap.setToolTip(
            _t("外周で、これより離れた点どうしは結びません。凹んだ部分が埋まる場合は小さく、端が欠ける場合は大きくします。", "Points farther apart than this are not connected along the outline. "
            "Decrease it if concave areas are filled; increase it if edges are missing.")
        )
        layout.addRow(_t("外周の最大点間隔:", "Max. gap on outline:"), self.spin_gap)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "scale": 1000.0 if self.combo_unit.currentIndex() == 0 else 1.0,
            "survey_axes": self.combo_axis.currentIndex() == 1,
            "max_gap_mm": self.spin_gap.value() * 1000.0,
        }


# ----------------------------------------------------------------------
# コマンド本体
# ----------------------------------------------------------------------
class Tool_MakeExcelSurface:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "survey.png").replace('\\', '/')
        return {
            'Pixmap': icon_path if os.path.exists(icon_path) else "",
            'MenuText': "エクセル座標読み込み",
            'ToolTip': "エクセルのXYZ座標からサーフェス（メッシュ）を作成します"
        }

    def _show_error(self, is_en, text):
        QtWidgets.QMessageBox.critical(None, "Error" if is_en else "エラー", text)

    def Activated(self):
        lang = get_language()
        is_en = (lang == "English")

        if not ensure_packages([("numpy", "numpy", "NumPy"), ("scipy", "scipy", "SciPy")]):
            return
        import numpy as np

        QtWidgets.QMessageBox.information(
            None,
            _t("ご案内", "Information"),
            _t("エクセル（.xlsx）、CSV / TXT、SIMA（.sim）のファイルを選択します。\n"
                 "エクセルとCSVは、A列・B列に平面座標、C列に標高を入力してください。\nSIMAは、標高の入った点をそのまま使います。", "Select an Excel (.xlsx), CSV/TXT or SIMA (.sim) file.\nIn Excel and CSV, columns A, B and C must contain the coordinates.")
        )
        file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
            None,
            _t("座標データを選択", "Select Coordinate Data"),
            "",
            "Excel / CSV / TXT / SIMA (*.xlsx *.xlsm *.csv *.txt *.sim);;All Files (*)"
        )
        if not file_path:
            return

        # 1. 読み込み
        try:
            points, skipped = load_points(file_path)
        except Exception as e:
            FreeCAD.Console.PrintError(f"Coordinate file error: {e}\n")
            self._show_error(
                is_en,
                _t(f"ファイルを読み込めませんでした:\n{e}", f"Could not read the file:\n{e}")
            )
            return

        if len(points) < 3:
            self._show_error(
                is_en,
                _t("有効な座標が3点以上ありません。\nA列・B列・C列に数値が入力されているか（SIMAは、標高の入った点があるか）確認してください。", "At least 3 valid points are required.\nPlease check the numbers in columns A, B and C (SIMA: points with elevation).")
            )
            return

        # 2. 設定
        dlg = ExcelSurfaceDialog(file_path, points, skipped, FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()

        # 3. サーフェス作成
        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("Excel_Surface")
        doc.openTransaction("CreateExcelSurface")
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("データ処理中", lang),
                    initial_text=translate_text("サーフェス（メッシュ）を計算中...", lang)
                )
                xyz = np.array(points, dtype=np.float64) * vals["scale"]
                if vals["survey_axes"]:
                    xyz = xyz[:, [1, 0, 2]]  # 測量座標: X=北 → 画面の縦、Y=東 → 画面の横

                # 平面位置が同じ点は最初の1点だけを使う
                _, first_idx, inverse = np.unique(
                    np.round(xyz[:, :2], 3), axis=0, return_index=True, return_inverse=True
                )
                n_dup = len(xyz) - len(first_idx)
                n_conflict = 0
                if n_dup:
                    ref_z = xyz[first_idx, 2][inverse.reshape(-1)]
                    n_conflict = int(np.count_nonzero(np.abs(xyz[:, 2] - ref_z) > 1.0))
                    xyz = xyz[np.sort(first_idx)]

                rank_xy = xyz[:, :2] - xyz[:, :2].mean(axis=0)
                if len(xyz) < 3 or np.linalg.matrix_rank(rank_xy, tol=1e-3) < 2:
                    raise ValueError(
                        _t("すべての点が一直線上にあるため、面を作れません。", "All points lie on a single line.")
                    )

                tri, gap = build_terrain_tin(xyz, vals["max_gap_mm"])
                if len(tri) == 0:
                    raise ValueError(
                        _t("面を作れませんでした。「外周の最大点間隔」を大きくしてください。", "No faces were created. Please increase the maximum gap.")
                    )

                bar.update(70, translate_text("サーフェス（メッシュ）を計算中...", lang))
                vecs = [FreeCAD.Vector(*p) for p in xyz.tolist()]
                facets = [(vecs[a], vecs[b], vecs[c]) for a, b, c in tri.tolist()]

                mesh_obj = doc.addObject("Mesh::Feature", "Excel_Surface")
                mesh_obj.Mesh = Mesh.Mesh(facets)
                mesh_obj.ViewObject.ShapeColor = (0.6, 0.8, 0.4)

                doc.commitTransaction()
                doc.recompute()
                bar.update(100, translate_text("完了！", lang))
        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"Excel surface error: {e}\n")
            self._show_error(
                is_en,
                _t(f"処理中にエラーが発生しました:\n{e}", f"An error occurred during processing:\n{e}")
            )
            return

        if FreeCADGui.activeView():
            FreeCADGui.activeView().fitAll()

        # 4. 結果
        p, q, r = xyz[tri[:, 0], :2], xyz[tri[:, 1], :2], xyz[tri[:, 2], :2]
        area_m2 = float(np.abs(
            (q[:, 0] - p[:, 0]) * (r[:, 1] - p[:, 1]) - (r[:, 0] - p[:, 0]) * (q[:, 1] - p[:, 1])
        ).sum()) / 2.0 / 1e6
        n_unused = len(xyz) - len(np.unique(tri))
        # メッシュは単精度で保存されるため、原点から遠い座標は丸められる
        max_xy = float(np.abs(xyz[:, :2]).max())
        step_mm = float(np.spacing(np.float32(max_xy)))
        row_list = ", ".join(str(n) for n in skipped[:10]) + (" ..." if len(skipped) > 10 else "")

        if is_en:
            lines = [
                f"Created a surface from {len(xyz):,} points.",
                "",
                f"Faces: {len(tri):,}",
                f"Horizontal area: {area_m2:,.2f} m2",
                f"Max. gap on outline: {gap / 1000.0:,.2f} m",
            ]
            if skipped:
                lines.append(f"* Skipped {len(skipped)} row(s) with missing or invalid values: {row_list}")
            if n_dup:
                lines.append(f"* Ignored {n_dup} duplicate point(s) ({n_conflict} with a different elevation)")
            if n_unused:
                lines.append(f"* {n_unused} point(s) were not used (too far from the others)")
            if step_mm >= 1.0:
                lines.append(f"* Coordinates are far from the origin: positions are rounded to about {step_mm:.0f} mm")
            lines += ["", "Please check that the outline is correct in the 3D view."]
        else:
            lines = [
                f"{len(xyz):,} 個の座標点からサーフェスを作成しました。",
                "",
                f"・面の数: {len(tri):,}",
                f"・水平面積: {area_m2:,.2f} m2",
                f"・外周の最大点間隔: {gap / 1000.0:,.2f} m",
            ]
            if skipped:
                lines.append(f"※空欄や数値以外を含む {len(skipped)} 行を読み飛ばしました（行: {row_list}）")
            if n_dup:
                lines.append(f"※平面位置が重複する {n_dup} 点を除きました（うち標高が異なる点: {n_conflict}）")
            if n_unused:
                lines.append(f"※ほかの点から離れている {n_unused} 点は、面に使われていません")
            if step_mm >= 1.0:
                lines.append(f"※原点から遠い座標のため、位置が約 {step_mm:.0f} mm 単位に丸められます")
            lines += ["", "外周の形が正しいか、3D画面で確認してください。"]

        QtWidgets.QMessageBox.information(
            None, _t("完了", "Completed"), "\n".join(lines)
        )


FreeCADGui.addCommand('Construction_MakeExcelSurface', Tool_MakeExcelSurface())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/CalcEarthworkParallelLOD.py
import os
import time

import FreeCAD
import FreeCADGui
import Mesh
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog
from Core.Language import get_language
from Core.PackageInstaller import ensure_packages

try:
    import numpy as np
except ImportError:
    np = None  # 実行時に案内を表示する（メニューから無言で消えるのを防ぐ）

# この点数未満の点群は三角網(TIN)を作って計算し、以上は格子ごとの平均標高で計算する
POINT_TIN_LIMIT = 100000
# DEMの最大セル数（超える場合は格子を自動で粗くする）
MAX_CELLS = 25_000_000
# 格子平均方式で埋める欠損の深さ（セル数）
INPAINT_STEPS = 2


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


def _is_mesh_object(obj):
    return getattr(obj, "Mesh", None) is not None and hasattr(obj.Mesh, "Topology")


def _is_point_cloud(obj):
    # Draftのワイヤーも Points プロパティを持つため、点群本体かどうかまで確認する
    return hasattr(getattr(obj, "Points", None), "Points")


def _t(ja, en):
    """表示言語に合わせて文章を選ぶ（途中に数値が入る文は辞書で訳せないため）"""
    return en if get_language() == "English" else ja


class Tool_CalcEarthworkParallelLOD:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "earthwork1.png").replace('\\', '/')

        return {
            'Pixmap': icon_path,
            'MenuText': "並列超高速土量計算 ＆ LODヒートマップ",
            'ToolTip': "境界クリッピング・点群穴埋め補間・超高速グラデーションヒートマップ付き土量計算"
        }

    # ------------------------------------------------------------------
    # 入力データの取得
    # ------------------------------------------------------------------
    def _extract_surface(self, obj):
        """
        (点座標 Nx3, 三角形の頂点番号 Mx3 または None, 種別) を返す。
        メッシュは実際の面情報を必ず使い、データのない凹部や穴を埋めないようにする。
        """
        if _is_mesh_object(obj):
            raw_pts, raw_tri = obj.Mesh.Topology
            pts = np.array([[p.x, p.y, p.z] for p in raw_pts], dtype=np.float64).reshape(-1, 3)
            tri = np.array([tuple(t) for t in raw_tri], dtype=np.int64).reshape(-1, 3)
            return pts, tri, "Mesh"
        if _is_point_cloud(obj):
            pts = np.array(
                [[p.x, p.y, p.z] for p in obj.Points.Points], dtype=np.float64
            ).reshape(-1, 3)
            return pts, None, "Points"
        return None, None, None

    def _extract_boundary_segments(self, obj, scale):
        """
        施工境界（ワイヤー・スケッチ等）を線分の配列 Nx4 (x1, y1, x2, y2) に変換する。
        円弧や曲線は細かく分割する。境界を作れない場合は None を返す。
        """
        shape = getattr(obj, "Shape", None)
        if shape is None or shape.isNull():
            return None

        segments = []
        for wire in shape.Wires:
            wire_segs = []
            for edge in wire.Edges:
                try:
                    is_line = isinstance(edge.Curve, (Part.Line, Part.LineSegment))
                except Exception:
                    is_line = False
                if is_line:
                    pts = [edge.Vertexes[0].Point, edge.Vertexes[-1].Point]
                else:
                    pts = list(edge.discretize(Number=65))
                for a, b in zip(pts, pts[1:]):
                    wire_segs.append((a.x / scale, a.y / scale, b.x / scale, b.y / scale))

            # 開いたワイヤーは始点と終点を結んで閉じる
            if wire_segs and not wire.isClosed():
                verts = wire.OrderedVertexes
                if len(verts) >= 3:
                    a, b = verts[-1].Point, verts[0].Point
                    wire_segs.append((a.x / scale, a.y / scale, b.x / scale, b.y / scale))
                else:
                    wire_segs = []
            segments.extend(wire_segs)

        if len(segments) < 3:
            return None
        return np.array(segments, dtype=np.float64)

    # ------------------------------------------------------------------
    # 点群 → 三角網（外周の凹みを埋めない）
    # ------------------------------------------------------------------
    def _triangulate_points(self, pts, max_gap=0.0):
        """
        点群から三角網を作り、外周側から max_gap より長い辺を持つ三角形を取り除く。
        内側にある三角形は、点間隔が広くても取り除かない。
        max_gap が 0 の場合は、辺の長さの中央値の4倍を自動で使う。
        """
        from scipy.spatial import Delaunay

        xy = pts[:, :2] - pts[:, :2].mean(axis=0)
        tri = Delaunay(xy).simplices.astype(np.int64)
        n_tri = len(tri)

        edges = np.sort(
            np.vstack((tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]])), axis=1
        )
        keys = edges[:, 0] * len(pts) + edges[:, 1]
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
            removable = (counts == 1) & is_long
            kill = alive & removable[tri_edges].any(axis=1)
            if not kill.any():
                break
            alive &= ~kill

        return tri[alive], gap

    # ------------------------------------------------------------------
    # DEM化
    # ------------------------------------------------------------------
    def _rasterize_triangles(self, pts, tri, x_min, y_min, dx, dy, nx, ny):
        """
        三角形の内側にあるセル中心だけに標高を与える。面のないセルは NaN のまま残す。
        面が重なる場合は高い方を採用する。
        """
        flat = np.full(nx * ny, np.nan, dtype=np.float64)
        if len(tri) == 0:
            return flat.reshape((ny, nx))

        # セル中心が整数になる座標系へ変換
        u = ((pts[:, 0] - x_min) / dx - 0.5)[tri]
        v = ((pts[:, 1] - y_min) / dy - 0.5)[tri]
        z = pts[:, 2][tri]

        det = (u[:, 1] - u[:, 0]) * (v[:, 2] - v[:, 0]) - (u[:, 2] - u[:, 0]) * (v[:, 1] - v[:, 0])
        eps = 1e-7
        i0 = np.maximum(np.ceil(u.min(axis=1) - eps), 0)
        i1 = np.minimum(np.floor(u.max(axis=1) + eps), nx - 1)
        j0 = np.maximum(np.ceil(v.min(axis=1) - eps), 0)
        j1 = np.minimum(np.floor(v.max(axis=1) + eps), ny - 1)

        ok = (np.abs(det) > 1e-12) & (i1 >= i0) & (j1 >= j0)
        if not ok.any():
            return flat.reshape((ny, nx))
        u, v, z, det = u[ok], v[ok], z[ok], det[ok]
        i0, i1, j0, j1 = (a[ok].astype(np.int64) for a in (i0, i1, j0, j1))

        def _fill(sel, off_i, off_j):
            """sel の各三角形について、外接範囲内のセルを一括判定して書き込む"""
            ii = i0[sel][:, None] + off_i[None, :]
            jj = j0[sel][:, None] + off_j[None, :]
            in_box = (ii <= i1[sel][:, None]) & (jj <= j1[sel][:, None])

            us, vs, zs, d = u[sel], v[sel], z[sel], det[sel][:, None]
            pu = ii - us[:, [0]]
            pv = jj - vs[:, [0]]
            l1 = (pu * (vs[:, [2]] - vs[:, [0]]) - pv * (us[:, [2]] - us[:, [0]])) / d
            l2 = (pv * (us[:, [1]] - us[:, [0]]) - pu * (vs[:, [1]] - vs[:, [0]])) / d
            l0 = 1.0 - l1 - l2

            hit = in_box & (l0 >= -eps) & (l1 >= -eps) & (l2 >= -eps)
            if hit.any():
                zz = l0 * zs[:, [0]] + l1 * zs[:, [1]] + l2 * zs[:, [2]]
                np.fmax.at(flat, (jj * nx + ii)[hit], zz[hit])

        # 外接範囲の大きさが近い三角形をまとめ、メモリを抑えながら処理する
        w = i1 - i0 + 1
        h = j1 - j0 + 1
        w2 = 2 ** np.ceil(np.log2(w)).astype(np.int64)
        h2 = 2 ** np.ceil(np.log2(h)).astype(np.int64)
        block = 1_000_000

        for bw, bh in np.unique(np.column_stack((w2, h2)), axis=0):
            members = np.flatnonzero((w2 == bw) & (h2 == bh))
            n_cells = int(bw) * int(bh)
            if n_cells <= block:
                off_j, off_i = (a.ravel() for a in np.indices((int(bh), int(bw))))
                step = max(1, block // n_cells)
                for s in range(0, len(members), step):
                    _fill(members[s:s + step], off_i, off_j)
            else:
                # 非常に大きな三角形は、1枚ずつ数行単位に分けて処理
                for t in members:
                    cols = int(w[t])
                    rows = max(1, block // cols)
                    base_i = np.arange(cols)
                    for r in range(0, int(h[t]), rows):
                        rr = np.arange(r, min(r + rows, int(h[t])))
                        _fill(
                            np.array([t]),
                            np.tile(base_i, len(rr)),
                            np.repeat(rr, cols)
                        )
            QtWidgets.QApplication.processEvents()

        return flat.reshape((ny, nx))

    def _rasterize_dense_points(self, pts, x_min, y_min, dx, dy, nx, ny):
        """大量点群用: セル内の点の平均標高。点のないセルは NaN"""
        ix = np.floor((pts[:, 0] - x_min) / dx)
        iy = np.floor((pts[:, 1] - y_min) / dy)
        # 範囲の右端・上端ちょうどの点は、最後のセルに含める
        ix[pts[:, 0] == x_min + nx * dx] = nx - 1
        iy[pts[:, 1] == y_min + ny * dy] = ny - 1
        valid = (ix >= 0) & (ix < nx) & (iy >= 0) & (iy < ny)
        flat_idx = (iy[valid] * nx + ix[valid]).astype(np.int64)

        counts = np.bincount(flat_idx, minlength=nx * ny)
        sums = np.bincount(flat_idx, weights=pts[valid, 2], minlength=nx * ny)
        dem = np.full(nx * ny, np.nan, dtype=np.float64)
        has = counts > 0
        dem[has] = sums[has] / counts[has]
        return dem.reshape((ny, nx))

    def _shift_any(self, mask, steps):
        """真のセルを周囲8方向へ steps セル分広げる"""
        out = mask
        for _ in range(steps):
            p = np.pad(out, 1, mode='constant', constant_values=False)
            rows = p[:-2] | p[1:-1] | p[2:]
            out = rows[:, :-2] | rows[:, 1:-1] | rows[:, 2:]
        return out

    def _inpaint_dem_nan(self, dem, steps=INPAINT_STEPS):
        """
        点群の小さな欠損を周囲8セルの平均で補間する。
        膨張→収縮で「内側の隙間」だけを対象にし、外周より外へは広げない。
        """
        valid = ~np.isnan(dem)
        padded = np.pad(valid, steps, mode='constant', constant_values=False)
        grown = self._shift_any(padded, steps)
        # 収縮（配列の外側は偽として扱う）
        closed = ~self._shift_any(np.pad(~grown, steps, mode='constant', constant_values=True), steps)
        cut = 2 * steps
        target = closed[cut:-cut, cut:-cut] & ~valid

        filled = dem.copy()
        for _ in range(steps):
            todo = target & np.isnan(filled)
            if not todo.any():
                break
            p = np.pad(filled, 1, mode='constant', constant_values=np.nan)
            ok = ~np.isnan(p)
            val = np.where(ok, p, 0.0)
            total = np.zeros_like(filled)
            count = np.zeros(filled.shape, dtype=np.int64)
            ny, nx = filled.shape
            for oy in range(3):
                for ox in range(3):
                    if oy == 1 and ox == 1:
                        continue
                    total += val[oy:oy + ny, ox:ox + nx]
                    count += ok[oy:oy + ny, ox:ox + nx]
            write = todo & (count > 0)
            filled[write] = total[write] / count[write]
        return filled

    def _boundary_mask(self, segments, x_min, y_min, dx, dy, nx, ny):
        """境界線の内側にあるセル中心を真にする（内側の線は穴として扱う）"""
        mask = np.zeros((ny, nx), dtype=bool)
        x1 = (segments[:, 0] - x_min) / dx - 0.5
        y1 = (segments[:, 1] - y_min) / dy - 0.5
        x2 = (segments[:, 2] - x_min) / dx - 0.5
        y2 = (segments[:, 3] - y_min) / dy - 0.5

        j_from = max(0, int(np.floor(min(y1.min(), y2.min()))))
        j_to = min(ny - 1, int(np.ceil(max(y1.max(), y2.max()))))
        for j in range(j_from, j_to + 1):
            cross = (y1 <= j) != (y2 <= j)
            if not cross.any():
                continue
            xs = np.sort(
                x1[cross] + (j - y1[cross]) * (x2[cross] - x1[cross]) / (y2[cross] - y1[cross])
            )
            for a, b in zip(xs[0::2], xs[1::2]):
                lo = max(0, int(np.ceil(a)))
                hi = min(nx - 1, int(np.floor(b)))
                if hi >= lo:
                    mask[j, lo:hi + 1] = True
        return mask

    # ------------------------------------------------------------------
    # 土量計算
    # ------------------------------------------------------------------
    def compute_parallel_earthwork(self, surf_exist, surf_plan, boundary=None, cell_size=0.2,
                                   do_inpaint=True, scale=1000.0, max_gap=0.0,
                                   progress_callback=None):
        """
        surf_* は (点座標, 三角形 または None)。scale は 1m あたりのモデル長さ。
        現況と計画の両方にデータがあるセルだけを積算する。
        """
        def _report(pct, text):
            if progress_callback:
                progress_callback(pct, text)
            QtWidgets.QApplication.processEvents()

        # 1. メートル換算と、点群の三角網化
        _report(15, _t("地形データを準備中...", "Preparing terrain data..."))
        prepared = []
        used_gaps = []
        for pts, tri in (surf_exist, surf_plan):
            if pts is None or len(pts) < 3:
                raise ValueError(_t("地形データの点が不足しています（3点以上必要です）。", "Not enough terrain points (at least 3 are required)."))
            pts_m = pts / scale
            if tri is None and len(pts_m) < POINT_TIN_LIMIT:
                tri, gap = self._triangulate_points(pts_m, max_gap)
                used_gaps.append(gap)
            prepared.append((pts_m, tri))

        # 2. 計算範囲（現況と計画の外接範囲の重なり）
        ex_xy, pl_xy = prepared[0][0][:, :2], prepared[1][0][:, :2]
        x_min, y_min = np.maximum(ex_xy.min(axis=0), pl_xy.min(axis=0))
        x_max, y_max = np.minimum(ex_xy.max(axis=0), pl_xy.max(axis=0))
        width, height = x_max - x_min, y_max - y_min
        if width <= 0 or height <= 0:
            raise ValueError(_t("現況と計画データの水平範囲（XY）が重なっていません。", "The existing and planned data do not overlap horizontally (XY)."))

        if (width / cell_size) * (height / cell_size) > MAX_CELLS:
            cell_size = float(np.sqrt(width * height / MAX_CELLS))
        nx = max(1, int(np.ceil(width / cell_size - 1e-6)))
        ny = max(1, int(np.ceil(height / cell_size - 1e-6)))
        # 端数を含めて範囲にぴったり合わせ、端のセルのはみ出しをなくす
        dx, dy = width / nx, height / ny

        # 3. DEM化
        dems = []
        for (pts_m, tri), pct, label in zip(prepared, (30, 50), (_t("現況", "Existing"), _t("計画", "Planned"))):
            _report(pct, _t(f"{label}DEMを作成中...", f"Creating the {label} DEM..."))
            if tri is not None:
                dem = self._rasterize_triangles(pts_m, tri, x_min, y_min, dx, dy, nx, ny)
            else:
                dem = self._rasterize_dense_points(pts_m, x_min, y_min, dx, dy, nx, ny)
                if do_inpaint:
                    _report(pct + 10, _t(f"{label}点群の欠損セルを補間中...", f"Filling gaps in the {label} point cloud..."))
                    dem = self._inpaint_dem_nan(dem)
            dems.append(dem)
        dem_exist, dem_plan = dems

        # 4. 施工境界でクリッピング
        if boundary is not None:
            _report(75, _t("施工境界でクリッピング中...", "Clipping to the work boundary..."))
            outside = ~self._boundary_mask(boundary, x_min, y_min, dx, dy, nx, ny)
            dem_exist[outside] = np.nan
            dem_plan[outside] = np.nan

        # 5. 差分と積算（プラス＝盛土、マイナス＝切土）
        _report(88, _t("土量を積算中...", "Adding up the volumes..."))
        dem_dz = dem_plan - dem_exist
        valid = ~np.isnan(dem_dz)
        n_valid = int(np.count_nonzero(valid))
        if n_valid == 0:
            raise ValueError(_t("現況と計画の両方にデータがある範囲が見つかりませんでした。", "No area with both existing and planned data was found."))

        dz = dem_dz[valid]
        cell_area = dx * dy
        n_one_side = int(np.count_nonzero(np.isnan(dem_exist) != np.isnan(dem_plan)))

        return {
            "cut": abs(float(dz[dz < 0].sum() * cell_area)),
            "fill": float(dz[dz > 0].sum() * cell_area),
            "dem_dz": dem_dz,
            "dem_top": np.fmax(dem_exist, dem_plan),
            "x_min": float(x_min), "y_min": float(y_min),
            "dx": float(dx), "dy": float(dy),
            "n_valid": n_valid,
            "area": n_valid * cell_area,
            "one_side_area": n_one_side * cell_area,
            "max_gap": max(used_gaps) if used_gaps else None,
        }

    # ------------------------------------------------------------------
    # ヒートマップ
    # ------------------------------------------------------------------
    def _generate_heatmap_layers(self, res, scale=1000.0, max_lod_res=120):
        """7段階の色別メッシュを、地形と同じ位置・標高（高い方の面の5cm上）に作る"""
        dem_dz, dem_top = res["dem_dz"], res["dem_top"]
        ny, nx = dem_dz.shape
        cols = np.unique(np.linspace(0, nx - 1, min(nx, max_lod_res + 1)).round().astype(np.int64))
        rows = np.unique(np.linspace(0, ny - 1, min(ny, max_lod_res + 1)).round().astype(np.int64))

        sub_dz = dem_dz[np.ix_(rows, cols)]
        sub_z = dem_top[np.ix_(rows, cols)] + 0.05
        xs = res["x_min"] + (cols + 0.5) * res["dx"]
        ys = res["y_min"] + (rows + 0.5) * res["dy"]

        valid_dz = sub_dz[~np.isnan(sub_dz)]
        if len(valid_dz) == 0:
            return []

        max_val = max(0.5, float(np.percentile(np.abs(valid_dz), 98)))
        t1, t2 = max_val * 0.2, max_val * 0.6
        inf = float("inf")
        layers = [
            {"name": _t("1_大切土 (Deep Cut)", "1_Deep Cut"),       "color": (0.85, 0.05, 0.05), "range": (-inf, -t2),   "facets": []},
            {"name": _t("2_中切土 (Mid Cut)", "2_Mid Cut"),        "color": (1.00, 0.40, 0.10), "range": (-t2, -t1),    "facets": []},
            {"name": _t("3_小切土 (Low Cut)", "3_Low Cut"),        "color": (0.95, 0.85, 0.10), "range": (-t1, -0.05),  "facets": []},
            {"name": _t("4_施工境界 (±0 Boundary)", "4_Boundary (±0)"),  "color": (0.10, 0.85, 0.20), "range": (-0.05, 0.05), "facets": []},
            {"name": _t("5_小盛土 (Low Fill)", "5_Low Fill"),       "color": (0.10, 0.85, 0.95), "range": (0.05, t1),    "facets": []},
            {"name": _t("6_中盛土 (Mid Fill)", "6_Mid Fill"),       "color": (0.15, 0.45, 0.95), "range": (t1, t2),      "facets": []},
            {"name": _t("7_大盛土 (Deep Fill)", "7_Deep Fill"),      "color": (0.05, 0.10, 0.85), "range": (t2, inf),     "facets": []},
        ]

        def _add(corners):
            mean_dz = sum(sub_dz[r, c] for r, c in corners) / 3.0
            if np.isnan(mean_dz):
                return
            for layer in layers:
                if layer["range"][0] <= mean_dz < layer["range"][1]:
                    layer["facets"].append(tuple(
                        FreeCAD.Vector(
                            float(xs[c]) * scale, float(ys[r]) * scale, float(sub_z[r, c]) * scale
                        )
                        for r, c in corners
                    ))
                    return

        for r in range(len(rows) - 1):
            for c in range(len(cols) - 1):
                _add(((r, c), (r, c + 1), (r + 1, c + 1)))
                _add(((r, c), (r + 1, c + 1), (r + 1, c)))

        return layers

    def _create_heatmap_objects(self, doc, res, scale):
        """ヒートマップをツリーへ追加し、面数を返す"""
        total = 0
        doc.openTransaction("CreateEarthworkHeatmap")
        try:
            group_obj = doc.addObject("App::DocumentObjectGroup", "LOD_Earthwork_Heatmap")
            for idx, layer in enumerate(self._generate_heatmap_layers(res, scale), start=1):
                facets = layer["facets"]
                if not facets:
                    continue
                m_obj = doc.addObject("Mesh::Feature", f"Heatmap_{idx}")
                m_obj.Label = layer["name"]
                m_obj.Mesh = Mesh.Mesh(facets)
                m_obj.ViewObject.ShapeColor = layer["color"]
                m_obj.ViewObject.Lighting = "Two side"
                m_obj.ViewObject.CreaseAngle = 25.0
                group_obj.addObject(m_obj)
                total += len(facets)
            doc.commitTransaction()
        except Exception:
            doc.abortTransaction()
            raise
        doc.recompute()
        return total

    # ------------------------------------------------------------------
    # コマンド本体
    # ------------------------------------------------------------------
    def Activated(self):
        global np
        if np is None:
            if not ensure_packages([("numpy", "numpy", "NumPy")]):
                return
            import numpy
            np = numpy

        sel = FreeCADGui.Selection.getSelection()
        surf_objs = [o for o in sel if _is_mesh_object(o) or _is_point_cloud(o)]
        boundary_objs = [
            o for o in sel
            if o not in surf_objs and hasattr(o, "Shape")
            and not o.Shape.isNull() and len(o.Shape.Wires) > 0
        ]

        if len(surf_objs) != 2:
            QtWidgets.QMessageBox.warning(
                None, _t("選択エラー", "Selection Error"),
                _t(
                    "【選択方法】\n"
                    "① 現況データ（メッシュまたは点群）\n"
                    "② 計画データ（メッシュまたは点群）\n"
                    "③ 施工境界ポリゴン（ワイヤーやスケッチ、任意）\n"
                    "を選択して実行してください。\n\n"
                    f"（選択中の地形データ: {len(surf_objs)} 個 / 必要数: 2 個）",
                    "Select the following, then run this tool:\n"
                    "1) Existing ground (mesh or point cloud)\n"
                    "2) Planned ground (mesh or point cloud)\n"
                    "3) Work boundary polygon (wire or sketch, optional)\n\n"
                    f"(Terrain data selected: {len(surf_objs)} / required: 2)"
                )
            )
            return

        obj1, obj2 = surf_objs
        pts1, tri1, type1 = self._extract_surface(obj1)
        pts2, tri2, type2 = self._extract_surface(obj2)
        if len(pts1) < 3 or len(pts2) < 3:
            QtWidgets.QMessageBox.warning(None, _t("エラー", "Error"), _t("地形データの点が不足しています（3点以上必要です）。", "Not enough terrain points (at least 3 are required)."))
            return

        needs_tin = any(
            tri is None and len(pts) < POINT_TIN_LIMIT
            for pts, tri in ((pts1, tri1), (pts2, tri2))
        )
        if needs_tin and not ensure_packages([("scipy", "scipy", "SciPy")]):
            return

        span_max = max(float(np.ptp(pts1[:, 0])), float(np.ptp(pts2[:, 0])))

        # UIダイアログ
        dialog = TranslatedDialog(FreeCADGui.getMainWindow())
        dialog.setWindowTitle("並列超高速土量計算 ＆ LODヒートマップ")
        dialog.resize(500, 360)
        layout = QtWidgets.QFormLayout(dialog)

        combo_exist = QtWidgets.QComboBox()
        combo_exist.addItems([
            f"{obj.Label} ({len(pts):,} {_t('点', 'points')})"
            for obj, pts in ((obj1, pts1), (obj2, pts2))
        ])
        layout.addRow("【現況】(施工前) データ:", combo_exist)

        combo_bound = QtWidgets.QComboBox()
        combo_bound.addItem("指定なし (両方にデータがある範囲すべて)")
        for b_obj in boundary_objs:
            combo_bound.addItem(f"{_t('境界ポリゴン', 'Boundary polygon')}: {b_obj.Label}")
        if boundary_objs:
            combo_bound.setCurrentIndex(1)
        layout.addRow("施工境界ポリゴン:", combo_bound)

        combo_scale = QtWidgets.QComboBox()
        combo_scale.addItems([
            "CAD単位 (mm) - 内部でメートル自動換算",
            "土木測量単位 (m) - メートル直接計算"
        ])
        combo_scale.setCurrentIndex(0 if span_max > 1000.0 else 1)
        layout.addRow("座標単位系:", combo_scale)

        combo_res = QtWidgets.QComboBox()
        combo_res.addItems([
            "0.10 m (10cm格子)",
            "0.20 m (20cm格子)",
            "0.50 m (50cm格子)",
            "1.00 m (1.0m格子：概算)"
        ])
        combo_res.setCurrentIndex(1)
        layout.addRow("DEM計算解像度:", combo_res)

        spin_l = QtWidgets.QDoubleSpinBox()
        spin_l.setRange(0.5, 2.0)
        spin_l.setSingleStep(0.05)
        spin_l.setValue(1.00)
        layout.addRow("土量変化率 L (ほぐし率):", spin_l)

        spin_c = QtWidgets.QDoubleSpinBox()
        spin_c.setRange(0.5, 2.0)
        spin_c.setSingleStep(0.05)
        spin_c.setValue(1.00)
        layout.addRow("土量変化率 C (締固め率):", spin_c)

        spin_gap = QtWidgets.QDoubleSpinBox()
        spin_gap.setRange(0.0, 1000.0)
        spin_gap.setDecimals(2)
        spin_gap.setSingleStep(0.5)
        spin_gap.setValue(0.0)
        spin_gap.setSuffix(" m (0 = 自動)")
        spin_gap.setToolTip(_t(
            "点群の外周で、これより離れた点どうしは結びません。凹んだ部分が埋まる場合は小さくします。",
            "Points farther apart than this are not connected along the outline. "
            "Use a smaller value if hollow areas are filled in."
        ))
        spin_gap.setEnabled(needs_tin)
        layout.addRow("点群の外周の最大点間隔:", spin_gap)

        chk_inpaint = QtWidgets.QCheckBox("大量点群の小さな欠損セルを自動補間する (10万点以上)")
        chk_inpaint.setChecked(True)
        layout.addRow("", chk_inpaint)

        chk_lod = QtWidgets.QCheckBox("切盛ヒートマップ（7色カラーメッシュ）を描画する")
        chk_lod.setChecked(True)
        layout.addRow("", chk_lod)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(dialog.accept)
        btn_box.rejected.connect(dialog.reject)
        layout.addRow(btn_box)

        if _exec_dialog(dialog) != QtWidgets.QDialog.Accepted:
            return

        surf_exist, surf_plan = (pts1, tri1), (pts2, tri2)
        if combo_exist.currentIndex() != 0:
            surf_exist, surf_plan = surf_plan, surf_exist
        scale = 1000.0 if combo_scale.currentIndex() == 0 else 1.0
        cell_size = [0.10, 0.20, 0.50, 1.00][combo_res.currentIndex()]
        val_l, val_c = spin_l.value(), spin_c.value()

        boundary = None
        if combo_bound.currentIndex() > 0:
            boundary = self._extract_boundary_segments(
                boundary_objs[combo_bound.currentIndex() - 1], scale
            )
            if boundary is None:
                # 境界を無視したまま計算すると過大な土量になるため中断する
                QtWidgets.QMessageBox.warning(
                    None, _t("エラー", "Error"),
                    _t("施工境界ポリゴンを読み取れませんでした。閉じた線を選択してください。", "Could not read the work boundary polygon. Please select a closed line.")
                )
                return

        try:
            t_start = time.time()
            total_lod_facets = 0
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=_t("土量計算中", "Calculating Earthwork Volume"),
                    initial_text=_t("地形データを解析中...", "Analyzing terrain data...")
                )
                res = self.compute_parallel_earthwork(
                    surf_exist, surf_plan,
                    boundary=boundary,
                    cell_size=cell_size,
                    do_inpaint=chk_inpaint.isChecked(),
                    scale=scale,
                    max_gap=spin_gap.value(),
                    progress_callback=bar.update
                )
                if chk_lod.isChecked():
                    bar.update(94, _t("7色ヒートマップを作成中...", "Creating the 7-color heatmap..."))
                    total_lod_facets = self._create_heatmap_objects(obj1.Document, res, scale)
                bar.update(100, _t("完了", "Done"))
            t_elapsed = time.time() - t_start

            cut, fill = res["cut"], res["fill"]
            fill_bank = fill / val_c            # 盛土に必要な地山土量
            balance = cut - fill_bank           # プラス＝残土、マイナス＝不足土
            if balance > 0.005:
                balance_text = _t(f"残土 {balance:,.2f} m3", f"{balance:,.2f} m3 surplus soil")
            elif balance < -0.005:
                balance_text = _t(f"不足土 {-balance:,.2f} m3", f"{-balance:,.2f} m3 soil shortage")
            else:
                balance_text = _t("過不足なし", "balanced")

            lines = [
                _t("【土量計算結果】", "Earthwork Volume Results"),
                "",
                _t(f"・計算処理時間 : {t_elapsed:.2f} 秒", f"- Calculation time : {t_elapsed:.2f} s"),
                _t("・計算面積     : ", "- Calculated area : ")
                + f"{res['area']:,.2f} m2 ({res['n_valid']:,} {_t('セル', 'cells')})",
                _t("・格子の大きさ : ", "- Grid size : ") + f"{res['dx']:.3f} x {res['dy']:.3f} m",
            ]
            if res["max_gap"] is not None:
                lines.append(
                    _t("・点群の外周の最大点間隔 : ", "- Max. point spacing at outline : ") + f"{res['max_gap']:.2f} m"
                )
            if res["one_side_area"] > 0:
                lines.append(
                    _t("・片方の地形しかなく除外した面積 : ", "- Excluded area (only one data set) : ")
                    + f"{res['one_side_area']:,.2f} m2"
                )
            lines += [
                "--------------------------------------------------",
                _t("【設計土量】", "Design Volume"),
                _t(f"  ▼ 切土量 (Cut) : {cut:,.2f} m3", f"  ▼ Cut : {cut:,.2f} m3"),
                _t(f"  ▲ 盛土量 (Fill): {fill:,.2f} m3", f"  ▲ Fill : {fill:,.2f} m3"),
                _t(f"  ■ 切土 - 盛土  : {cut - fill:,.2f} m3", f"  ■ Cut - Fill : {cut - fill:,.2f} m3"),
                "--------------------------------------------------",
                _t(
                    f"【施工土量 (変化率 L={val_l:.2f}, C={val_c:.2f})】",
                    f"Construction Volume (factors L={val_l:.2f}, C={val_c:.2f})"
                ),
                _t(
                    f"  ・切土の運搬土量 (切土×L)     : {cut * val_l:,.2f} m3",
                    f"  - Cut to haul, loose (Cut x L) : {cut * val_l:,.2f} m3"
                ),
                _t(
                    f"  ・盛土に必要な地山土量 (盛土/C): {fill_bank:,.2f} m3",
                    f"  - Bank soil needed for fill (Fill / C) : {fill_bank:,.2f} m3"
                ),
                _t(
                    f"  ■ 差引 (切土 - 盛土/C、地山換算): {balance_text}",
                    f"  ■ Balance (Cut - Fill / C, bank volume) : {balance_text}"
                ),
            ]
            if total_lod_facets:
                lines += [
                    "",
                    _t(
                        f"※ツリーに『LOD_Earthwork_Heatmap』を作成しました（{total_lod_facets:,} 面）。\n"
                        "　色ごとに表示/非表示を切り替えられます。",
                        f"* 'LOD_Earthwork_Heatmap' was added to the tree ({total_lod_facets:,} faces).\n"
                        "  You can show or hide each color."
                    ),
                ]
            QtWidgets.QMessageBox.information(None, _t("計算完了", "Calculation Completed"), "\n".join(lines))

        except Exception as e:
            FreeCAD.Console.PrintError(_t(f"土量計算エラー: {str(e)}\n", f"Earthwork calculation error: {str(e)}\n"))
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(f"処理中にエラーが発生しました:\n{str(e)}", f"An error occurred during processing:\n{str(e)}"))


FreeCADGui.addCommand('Construction_CalcEarthworkParallelLOD', Tool_CalcEarthworkParallelLOD())

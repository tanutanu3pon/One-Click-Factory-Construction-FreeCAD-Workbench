# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/CalcEarthworkSolid.py
import os

import FreeCAD
import FreeCADGui
import Mesh
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language
from Core.PackageInstaller import ensure_packages

try:
    import numpy as np
except ImportError:
    np = None  # 実行時に案内を表示する

# この面数以下なら土量モデルをPartソリッドで出力し、超える場合はメッシュで出力する
MAX_SOLID_FACETS = 10000
# 断片（重なった三角形）がこの数を超える場合、重くなるため立体モデルは作らない
MAX_BODY_PIECES = 100000
# 一度に処理する三角形の組の数（メモリ使用量の上限）
PAIR_BLOCK = 200000


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


# ----------------------------------------------------------------------
# 2つの三角網(TIN)を重ね合わせて、共通範囲の土量を厳密に求める
# ----------------------------------------------------------------------
def _prepare_tin(pts, tri, origin):
    """三角形を平面上で反時計回りにそろえ、(頂点座標 Nx3x3, 平面積の合計) を返す"""
    t = (pts - origin)[tri]
    area2 = (
        (t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1])
        - (t[:, 2, 0] - t[:, 0, 0]) * (t[:, 1, 1] - t[:, 0, 1])
    )
    flip = area2 < 0
    t[flip] = t[flip][:, [0, 2, 1]]
    area2 = np.abs(area2)
    keep = area2 > 1e-12 * max(1e-300, float(area2.max()))
    return t[keep], float(area2[keep].sum()) / 2.0


def _plane_coeffs(t):
    """各三角形の標高を z = a*x + b*y + c で表す係数"""
    p, u, v = t[:, 0], t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    det = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    a = (u[:, 2] * v[:, 1] - v[:, 2] * u[:, 1]) / det
    b = (v[:, 2] * u[:, 0] - u[:, 2] * v[:, 0]) / det
    return np.column_stack((a, b, p[:, 2] - a * p[:, 0] - b * p[:, 1]))


def _candidate_pairs(ta, tb):
    """外接矩形が重なる三角形の組 (ia, ib) を、格子で絞り込んで求める"""
    lo_a, hi_a = ta[:, :, :2].min(axis=1), ta[:, :, :2].max(axis=1)
    lo_b, hi_b = tb[:, :, :2].min(axis=1), tb[:, :, :2].max(axis=1)
    g_lo = np.maximum(lo_a.min(axis=0), lo_b.min(axis=0))
    g_hi = np.minimum(hi_a.max(axis=0), hi_b.max(axis=0))
    empty = np.zeros(0, dtype=np.int64)
    if np.any(g_hi <= g_lo):
        return empty, empty

    span = g_hi - g_lo
    n_cells = float(np.clip(max(len(ta), len(tb)) / 2.0, 1, 1_000_000))
    size = float(np.sqrt(span[0] * span[1] / n_cells))
    dims = np.clip(np.ceil(span / size), 1, 4096).astype(np.int64)
    cell = span / dims

    def _cells(lo, hi):
        c0 = np.clip(np.floor((lo - g_lo) / cell), 0, dims - 1).astype(np.int64)
        c1 = np.clip(np.floor((hi - g_lo) / cell), 0, dims - 1).astype(np.int64)
        idx = np.flatnonzero(np.all((hi >= g_lo) & (lo <= g_hi), axis=1))
        c0, c1 = c0[idx], c1[idx]
        w = c1 - c0 + 1
        n = w[:, 0] * w[:, 1]
        rep = np.repeat(np.arange(len(idx)), n)
        k = np.arange(int(n.sum())) - np.repeat(np.cumsum(n) - n, n)
        cx = c0[rep, 0] + k % w[rep, 0]
        cy = c0[rep, 1] + k // w[rep, 0]
        return idx[rep], cy * dims[0] + cx

    ia, ca = _cells(lo_a, hi_a)
    ib, cb = _cells(lo_b, hi_b)
    order = np.argsort(cb, kind="stable")
    ib, cb = ib[order], cb[order]
    left = np.searchsorted(cb, ca, side="left")
    n = np.searchsorted(cb, ca, side="right") - left

    out_a, out_b = [], []
    ends = np.cumsum(n)
    start = 0
    while start < len(ca):
        base = ends[start - 1] if start else 0
        stop = max(start + 1, int(np.searchsorted(ends, base + 2_000_000, side="right")))
        m = n[start:stop]
        rep = np.repeat(np.arange(start, stop), m)
        k = np.arange(int(m.sum())) - np.repeat(np.cumsum(m) - m, m)
        a, b, c = ia[rep], ib[left[rep] + k], ca[rep]
        lo = np.maximum(lo_a[a], lo_b[b])
        ok = np.all(lo <= np.minimum(hi_a[a], hi_b[b]), axis=1)
        # 複数の格子で見つかる組は、重なり部分の左下を含む格子で1回だけ採用する
        h = np.clip(np.floor((lo - g_lo) / cell), 0, dims - 1).astype(np.int64)
        ok &= (h[:, 1] * dims[0] + h[:, 0]) == c
        out_a.append(a[ok])
        out_b.append(b[ok])
        start = stop
    return np.concatenate(out_a), np.concatenate(out_b)


def _clip(poly, count, coef):
    """多角形群 (N, K, 2) を、半平面 a*x + b*y + c >= 0 で一括して切り取る"""
    n, k, _ = poly.shape
    idx = np.arange(k)[None, :]
    used = idx < count[:, None]
    nxt = np.where(idx + 1 < count[:, None], idx + 1, 0)
    d = poly[:, :, 0] * coef[:, None, 0] + poly[:, :, 1] * coef[:, None, 1] + coef[:, None, 2]
    rows = np.arange(n)[:, None]
    p2, d2 = poly[rows, nxt], d[rows, nxt]

    inside = used & (d >= 0)
    cross = used & ((d >= 0) != (d2 >= 0))
    den = np.where(cross, d - d2, 1.0)
    q = poly + (p2 - poly) * (d / den)[:, :, None]

    out = np.empty((n, 2 * k, 2))
    out[:, 0::2], out[:, 1::2] = poly, q
    mask = np.empty((n, 2 * k), dtype=bool)
    mask[:, 0::2], mask[:, 1::2] = inside, cross
    new_count = mask.sum(axis=1)
    order = np.argsort(~mask, axis=1, kind="stable")[:, :max(1, int(new_count.max(initial=0)))]
    return out[rows, order], new_count


def _areas_and_integral(poly, count, coef):
    """各多角形の面積と、その上での a*x + b*y + c の積分値"""
    k = poly.shape[1]
    area = np.zeros(len(poly))
    integral = np.zeros(len(poly))
    f = poly[:, :, 0] * coef[:, None, 0] + poly[:, :, 1] * coef[:, None, 1] + coef[:, None, 2]
    p0 = poly[:, 0]
    for i in range(1, k - 1):
        ok = i + 1 < count
        u, v = poly[:, i] - p0, poly[:, i + 1] - p0
        a = np.where(ok, (u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]) / 2.0, 0.0)
        area += a
        integral += a * (f[:, 0] + f[:, i] + f[:, i + 1]) / 3.0
    return area, integral


def calc_tin_volumes(pts_exist, tri_exist, pts_plan, tri_plan, progress=None):
    """
    現況と計画の三角形を1組ずつ重ね、共通部分だけの切土・盛土を求める。
    戻り値の体積・面積はモデル単位。pieces は土量モデル作成用の断片。
    """
    origin = np.array([*(pts_exist[:, :2].min(axis=0)), 0.0])
    ta, area_a = _prepare_tin(pts_exist, tri_exist, origin)
    tb, area_b = _prepare_tin(pts_plan, tri_plan, origin)
    ia, ib = _candidate_pairs(ta, tb)
    pa, pb = _plane_coeffs(ta), _plane_coeffs(tb)

    # 計画側の三角形の各辺（内側が正になる半平面）
    e1 = tb[:, :, :2]
    e2 = tb[:, [1, 2, 0], :2]
    dx, dy = e2[..., 0] - e1[..., 0], e2[..., 1] - e1[..., 1]
    edge_coef = np.stack((-dy, dx, dy * e1[..., 0] - dx * e1[..., 1]), axis=-1)

    common = 0.0
    volume = {"fill": 0.0, "cut": 0.0}
    pieces = {"fill": [], "cut": []}
    span = max(float(np.ptp(ta[:, :, 0])), float(np.ptp(ta[:, :, 1])), 1e-9)
    min_area = (span * 1e-9) ** 2

    for s in range(0, len(ia), PAIR_BLOCK):
        a, b = ia[s:s + PAIR_BLOCK], ib[s:s + PAIR_BLOCK]
        poly, count = ta[a][:, :, :2].copy(), np.full(len(a), 3)
        for e in range(3):
            poly, count = _clip(poly, count, edge_coef[b, e])
            ok = count >= 3
            poly, count, a, b = poly[ok], count[ok], a[ok], b[ok]
            if len(a) == 0:
                break
        if len(a) == 0:
            continue

        diff = pb[b] - pa[a]  # 計画 - 現況
        area, _ = _areas_and_integral(poly, count, diff)
        common += float(area.sum())
        for kind, sign in (("fill", 1.0), ("cut", -1.0)):
            coef = diff * sign
            part, n = _clip(poly, count, coef)
            ok = n >= 3
            part, n, coef, aa, bb = part[ok], n[ok], coef[ok], a[ok], b[ok]
            if len(aa) == 0:
                continue
            area_k, vol_k = _areas_and_integral(part, n, coef)
            volume[kind] += float(vol_k.sum())
            ok = (area_k > min_area) & (vol_k > area_k * span * 1e-9)
            if ok.any():
                pieces[kind].append((part[ok], n[ok], pa[aa[ok]], pb[bb[ok]]))
        if progress:
            progress(min(1.0, (s + PAIR_BLOCK) / float(len(ia))))

    return {
        "fill": max(0.0, volume["fill"]), "cut": max(0.0, volume["cut"]),
        "area": common, "area_exist": area_a, "area_plan": area_b,
        "pieces": pieces, "origin": origin, "span": span,
    }


def build_body_facets(pieces, origin, span):
    """
    現況面と計画面に挟まれた土の部分を、閉じた三角形の集まり (点 Nx3, 三角形 Mx3) にする。
    隣の断片と接する内側の側面は作らない。
    """
    # 断片ごとの頂点列をまとめ、平面位置が同じ頂点を統合する
    xy_list, pa_list, pb_list, sizes = [], [], [], []
    for poly, n, pa, pb in pieces:
        mask = np.arange(poly.shape[1])[None, :] < n[:, None]
        xy_list.append(poly[mask])
        pa_list.append(np.repeat(pa, n, axis=0))
        pb_list.append(np.repeat(pb, n, axis=0))
        sizes.append(n)
    xy = np.concatenate(xy_list)
    pa, pb, sizes = np.concatenate(pa_list), np.concatenate(pb_list), np.concatenate(sizes)
    tol = span * 1e-8
    _, first, inv = np.unique(
        np.round(xy / tol).astype(np.int64), axis=0, return_index=True, return_inverse=True
    )
    inv = inv.reshape(-1)
    pos = xy[first]
    z_a = pos[:, 0] * pa[first, 0] + pos[:, 1] * pa[first, 1] + pa[first, 2]
    z_b = pos[:, 0] * pb[first, 0] + pos[:, 1] * pb[first, 1] + pb[first, 2]
    z_lo, z_hi = np.minimum(z_a, z_b), np.maximum(z_a, z_b)

    n_v = len(pos)
    pts = np.vstack((np.column_stack((pos, z_lo)), np.column_stack((pos, z_hi)))) + origin
    # 厚さゼロの点では、上面と下面が同じ頂点を共有する
    top_id = np.where(z_hi - z_lo > span * 1e-8, np.arange(n_v) + n_v, np.arange(n_v))

    faces, edges = [], []
    start = 0
    for size in sizes.tolist():
        ring = []
        for v in inv[start:start + size].tolist():
            if not ring or ring[-1] != v:
                ring.append(v)
        start += size
        while len(ring) > 1 and ring[0] == ring[-1]:
            ring.pop()
        if len(ring) < 3:
            continue
        for i in range(1, len(ring) - 1):
            a, b, c = ring[0], ring[i], ring[i + 1]
            if len({a, b, c}) < 3:
                continue
            faces.append((int(top_id[a]), int(top_id[b]), int(top_id[c])))
            faces.append((a, c, b))
        edges.extend(zip(ring, ring[1:] + ring[:1]))

    # 逆向きの辺がない辺だけが外周なので、そこに側面を立てる
    count = {}
    for e in edges:
        count[e] = count.get(e, 0) + 1
    for (a, b), n in count.items():
        for _ in range(n - count.get((b, a), 0)):
            ta_, tb_ = int(top_id[a]), int(top_id[b])
            if tb_ != b:
                faces.append((a, b, tb_))
            if ta_ != a:
                faces.append((a, tb_, ta_))
    return pts, np.array(faces, dtype=np.int64).reshape(-1, 3)


# ----------------------------------------------------------------------
# コマンド本体
# ----------------------------------------------------------------------
class Tool_CalcEarthworkSolid:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "earthwork.png").replace('\\', '/')
        return {
            'Pixmap': icon_path if os.path.exists(icon_path) else "",
            'MenuText': "切盛土量計算 (Solid方式)",
            'ToolTip': "2つのサーフェスが重なる範囲だけを対象に、切土・盛土の体積を厳密に計算し、立体モデルを作成します"
        }

    def _mesh_arrays(self, obj, is_en):
        """メッシュを配列に変換する。地形ではない閉じた立体はエラーにする"""
        raw_pts, raw_tri = obj.Mesh.Topology
        pts = np.array([[p.x, p.y, p.z] for p in raw_pts], dtype=np.float64).reshape(-1, 3)
        tri = np.array([tuple(t) for t in raw_tri], dtype=np.int64).reshape(-1, 3)
        if len(tri) == 0:
            raise ValueError(
                f"'{obj.Label}' has no faces." if is_en else f"「{obj.Label}」に面がありません。"
            )
        e = np.sort(np.vstack((tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]])), axis=1)
        _, n = np.unique(e[:, 0] * len(pts) + e[:, 1], return_counts=True)
        if not np.any(n == 1):
            raise ValueError(
                f"'{obj.Label}' is a closed body. Please select a terrain surface."
                if is_en
                else f"「{obj.Label}」は閉じた立体です。地形のサーフェスを選択してください。"
            )
        return pts, tri

    def _add_body(self, doc, name, res, kind, color):
        """土量モデルを追加する。ソリッドにできない場合は、同じ形のメッシュで出力する"""
        if not res["pieces"][kind]:
            return None
        pts, faces = build_body_facets(res["pieces"][kind], res["origin"], res["span"])
        if len(faces) == 0:
            return None
        vecs = [FreeCAD.Vector(*p) for p in pts.tolist()]
        mesh = Mesh.Mesh([(vecs[a], vecs[b], vecs[c]) for a, b, c in faces.tolist()])

        shape = None
        if len(faces) <= MAX_SOLID_FACETS:
            try:
                solids = []
                for part in mesh.getSeparateComponents():
                    sh = Part.Shape()
                    sh.makeShapeFromMesh(part.Topology, 0.01)
                    solid = Part.Solid(Part.Shell(sh.Faces))
                    if solid.Volume < 0:
                        solid.reverse()
                    solids.append(solid)
                total = sum(s.Volume for s in solids)
                # 体積が計算値と合うときだけ、正しいソリッドとして採用する
                if solids and abs(total - res[kind]) <= max(res[kind] * 0.01, 1e-9):
                    shape = solids[0] if len(solids) == 1 else Part.makeCompound(solids)
            except Exception:
                shape = None

        if shape is not None:
            obj = doc.addObject("Part::Feature", f"{name}_Solid")
            obj.Shape = shape
        else:
            obj = doc.addObject("Mesh::Feature", f"{name}_Mesh")
            obj.Mesh = mesh
        obj.ViewObject.ShapeColor = color
        return obj

    def Activated(self):
        global np
        lang = get_language()
        is_en = (lang == "English")
        if np is None:
            if not ensure_packages([("numpy", "numpy", "NumPy")]):
                return
            import numpy
            np = numpy

        sel = FreeCADGui.Selection.getSelection()
        if len(sel) != 2:
            QtWidgets.QMessageBox.warning(
                None, translate_text("エラー", lang),
                translate_text("比較する2つのサーフェスを選択してください。", lang)
            )
            return
        obj1, obj2 = sel
        if not hasattr(obj1, "Mesh") or not hasattr(obj2, "Mesh"):
            QtWidgets.QMessageBox.warning(
                None, translate_text("エラー", lang),
                translate_text("選択されたオブジェクトはメッシュデータではありません。", lang)
            )
            return

        dialog = TranslatedDialog(FreeCADGui.getMainWindow())
        dialog.setWindowTitle("Earthwork Volume (Solid)" if is_en else "Solid方式 切盛土量計算")
        dialog.resize(420, 140)
        layout = QtWidgets.QFormLayout(dialog)

        combo_exist = QtWidgets.QComboBox()
        combo_exist.addItems([obj1.Label, obj2.Label])
        layout.addRow("Existing ground:" if is_en else "【ベース】現況(施工前)データ:", combo_exist)

        combo_scale = QtWidgets.QComboBox()
        combo_scale.addItems(
            ["Model is in mm (1 m = 1000)", "Model is in m (1 m = 1)"]
            if is_en
            else ["モデルは mm 単位 (1m = 1000mm)", "モデルは m 単位 (1m = 1m)"]
        )
        bb1 = obj1.Mesh.BoundBox
        combo_scale.setCurrentIndex(0 if max(bb1.XLength, bb1.YLength) > 1000.0 else 1)
        layout.addRow("Unit:" if is_en else "単位系:", combo_scale)

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(dialog.accept)
        btn_box.rejected.connect(dialog.reject)
        layout.addRow(btn_box)

        if _exec_dialog(dialog) != QtWidgets.QDialog.Accepted:
            return

        obj_exist, obj_plan = (obj1, obj2) if combo_exist.currentIndex() == 0 else (obj2, obj1)
        unit = 1000.0 if combo_scale.currentIndex() == 0 else 1.0

        doc = obj1.Document
        doc.openTransaction("CalcEarthworkSolid")
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("処理中", lang),
                    initial_text="Reading surfaces..." if is_en else "地形データを読み込み中..."
                )
                pts_e, tri_e = self._mesh_arrays(obj_exist, is_en)
                pts_p, tri_p = self._mesh_arrays(obj_plan, is_en)

                text = "Calculating volumes..." if is_en else "共通範囲の土量を計算中..."
                bar.update(20, text)
                res = calc_tin_volumes(
                    pts_e, tri_e, pts_p, tri_p,
                    progress=lambda r: bar.update(20 + int(50 * r), text)
                )
                if res["area"] <= 0.0:
                    raise ValueError(
                        "The two surfaces do not overlap in plan." if is_en
                        else "2つのサーフェスの水平範囲が重なっていません。"
                    )

                bar.update(75, "Creating models..." if is_en else "土量モデルを作成中...")
                n_pieces = sum(len(p[1]) for kind in ("fill", "cut") for p in res["pieces"][kind])
                too_large = n_pieces > MAX_BODY_PIECES
                bodies = []
                if not too_large:
                    bodies = [
                        self._add_body(doc, "Volume_Fill", res, "fill", (0.2, 0.6, 1.0)),
                        self._add_body(doc, "Volume_Cut", res, "cut", (1.0, 0.4, 0.4)),
                    ]
                bodies = [b for b in bodies if b is not None]
                if bodies:
                    obj_exist.ViewObject.Visibility = False
                    obj_plan.ViewObject.Visibility = False

                doc.commitTransaction()
                doc.recompute()
                bar.update(100, translate_text("完了", lang))
        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"CalcEarthworkSolid error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                "Error" if is_en else "エラー",
                f"An error occurred during processing:\n{e}" if is_en
                else f"処理中にエラーが発生しました:\n{e}"
            )
            return

        fill_m3, cut_m3 = res["fill"] / unit ** 3, res["cut"] / unit ** 3
        area = res["area"] / unit ** 2
        only_e = max(0.0, res["area_exist"] - res["area"]) / unit ** 2
        only_p = max(0.0, res["area_plan"] - res["area"]) / unit ** 2
        line = "--------------------------------------"

        if is_en:
            title = "Calculation Completed"
            lines = [
                "[Earthwork Volume Result]", "",
                f"Calculated area (overlap): {area:,.2f} m2", line,
                f"▼ Cut Volume : {cut_m3:,.2f} m3",
                f"▲ Fill Volume: {fill_m3:,.2f} m3", line,
                f"Net (Cut - Fill): {cut_m3 - fill_m3:,.2f} m3",
            ]
            if only_e > 0.005 or only_p > 0.005:
                lines += ["", "* Excluded areas covered by only one surface:",
                          f"  Existing only: {only_e:,.2f} m2 / Plan only: {only_p:,.2f} m2"]
            if bodies:
                lines += ["", "* Volume models (blue: fill, red: cut) were added to the tree."]
            elif too_large:
                lines += ["", "* The terrain is very detailed, so no volume models were created."]
        else:
            title = "計算完了"
            lines = [
                "【切盛土量 計算結果】", "",
                f"計算面積 (2つの地形が重なる範囲): {area:,.2f} m2", line,
                f"▼ 切土 (Cut) : {cut_m3:,.2f} m3",
                f"▲ 盛土 (Fill): {fill_m3:,.2f} m3", line,
                f"差引 (切土 - 盛土): {cut_m3 - fill_m3:,.2f} m3",
            ]
            if only_e > 0.005 or only_p > 0.005:
                lines += ["", "※片方の地形しかないため除外した面積:",
                          f"　現況のみ {only_e:,.2f} m2 / 計画のみ {only_p:,.2f} m2"]
            if bodies:
                lines += ["", "※土量モデル（青: 盛土、赤: 切土）をツリーに出力しました。"]
            elif too_large:
                lines += ["", "※地形が細かく動作が重くなるため、土量モデルの作成は省略しました。"]
        QtWidgets.QMessageBox.information(None, title, "\n".join(lines))


FreeCADGui.addCommand('Construction_CalcEarthworkSolid', Tool_CalcEarthworkSolid())

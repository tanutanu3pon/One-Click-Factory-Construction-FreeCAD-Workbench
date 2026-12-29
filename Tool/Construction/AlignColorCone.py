# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets, QtGui, QtCore
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language


class AlignColorConeDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(AlignColorConeDialog, self).__init__(parent)
        self.setWindowTitle("カラーコーン自動整列")
        self.resize(380, 260)

        layout = QtWidgets.QFormLayout(self)

        self.spin_pitch = QtWidgets.QDoubleSpinBox()
        self.spin_pitch.setRange(500.0, 5000.0)
        self.spin_pitch.setValue(2000.0)
        self.spin_pitch.setSuffix(" mm (2.0m)")

        self.spin_min_pitch = QtWidgets.QDoubleSpinBox()
        self.spin_min_pitch.setRange(300.0, 5000.0)
        self.spin_min_pitch.setValue(1000.0)
        self.spin_min_pitch.setSuffix(" mm (1.0m)")

        # 基本間隔を超えないよう最小許容間隔の上限を連動
        self.spin_pitch.valueChanged.connect(self._sync_min_pitch_limit)
        self._sync_min_pitch_limit(self.spin_pitch.value())

        self.spin_cone_h = QtWidgets.QDoubleSpinBox()
        self.spin_cone_h.setRange(200.0, 1500.0)
        self.spin_cone_h.setValue(700.0)
        self.spin_cone_h.setSuffix(" mm")

        self.spin_base_w = QtWidgets.QDoubleSpinBox()
        self.spin_base_w.setRange(100.0, 1000.0)
        self.spin_base_w.setValue(380.0)
        self.spin_base_w.setSuffix(" mm")

        self.check_bar = QtWidgets.QCheckBox("コーンバーも自動で架け渡す")
        self.check_bar.setChecked(True)

        layout.addRow("<b>基本配置間隔 (バー長さ):</b>", self.spin_pitch)
        layout.addRow("<b>最小許容間隔 (未満で調整):</b>", self.spin_min_pitch)
        layout.addRow(QtWidgets.QLabel("<hr>"))
        layout.addRow("<b>コーンの高さ:</b>", self.spin_cone_h)
        layout.addRow("<b>コーンの土台幅:</b>", self.spin_base_w)
        layout.addRow(self.check_bar)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def _sync_min_pitch_limit(self, std_val):
        self.spin_min_pitch.setMaximum(std_val)
        if self.spin_min_pitch.value() > std_val:
            self.spin_min_pitch.setValue(std_val)

    def get_values(self):
        std_p = self.spin_pitch.value()
        min_p = min(self.spin_min_pitch.value(), std_p)
        return {
            "std_pitch": std_p,
            "min_pitch": min_p,
            "cone_h": self.spin_cone_h.value(),
            "base_w": self.spin_base_w.value(),
            "make_bar": self.check_bar.isChecked()
        }


class Tool_AlignColorCone:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "align_cone.png").replace('\\', '/')
        return {
            'Pixmap': icon_path,
            'MenuText': "沿線カラーコーン整列配置",
            'ToolTip': "選択した線分・閉曲線（DWG/DXF/スケッチ/曲線対応）に沿ってカラーコーンとコーンバーを自動整列配置します"
        }

    def _apply_parent_global_placement(self, shape, obj):
        """App::Part等の親コンテナによる移動・回転がある場合にワールド座標へ変換する"""
        if obj is None or shape is None or shape.isNull():
            return shape
        if hasattr(obj, "getGlobalPlacement") and hasattr(obj, "Placement"):
            try:
                g_pl = obj.getGlobalPlacement()
                l_pl = obj.Placement
                diff_pl = g_pl.multiply(l_pl.inverse())
                if diff_pl.Base.Length > 1e-6 or abs(diff_pl.Rotation.Angle) > 1e-6:
                    sh_copy = shape.copy()
                    sh_copy.transformShape(diff_pl.toMatrix())
                    return sh_copy
            except Exception:
                pass
        return shape

    def _discretize_wire(self, wire, step_dist=50.0):
        """Wireを離散点列と閉曲線フラグ (pts, is_closed) に変換する"""
        is_closed = bool(wire.isClosed())
        pts = []
        try:
            eff_step = min(step_dist, max(5.0, wire.Length / 120.0))
            pts = list(wire.discretize(Distance=eff_step))
        except Exception:
            pts = []

        if len(pts) < 2:
            for e in wire.Edges:
                try:
                    e_pts = list(e.discretize(Number=32))
                except Exception:
                    e_pts = [v.Point for v in e.Vertexes]
                if not e_pts:
                    continue
                if not pts:
                    pts.extend(e_pts)
                else:
                    if (e_pts[0] - pts[-1]).Length <= (e_pts[-1] - pts[-1]).Length:
                        pts.extend(e_pts[1:] if (e_pts[0] - pts[-1]).Length < 1e-3 else e_pts)
                    else:
                        rev = list(reversed(e_pts))
                        pts.extend(rev[1:] if (rev[0] - pts[-1]).Length < 1e-3 else rev)

        if len(pts) >= 3 and not is_closed:
            wire_len = sum((pts[k] - pts[k - 1]).Length for k in range(1, len(pts)))
            if wire_len > step_dist and (pts[0] - pts[-1]).Length <= max(5.0, step_dist * 0.25):
                is_closed = True

        return pts, is_closed

    def extract_discrete_paths(self, sel_objs, step_dist=50.0):
        """
        選択オブジェクト群から連続パスごとのリスト [(discrete_pts, is_closed), ...] を抽出する。
        バラバラのDXF線分は自動連結し、閉曲線や離れた複数路線は独立パスとして保持する。
        """
        raw_edges = []

        for sel in sel_objs:
            obj = getattr(sel, "Object", None)
            shapes = []

            if getattr(sel, "HasSubObjects", False) and sel.SubObjects:
                for sub in sel.SubObjects:
                    shapes.append(self._apply_parent_global_placement(sub, obj))
            elif obj is not None and hasattr(obj, "Shape") and not obj.Shape.isNull():
                shapes.append(self._apply_parent_global_placement(obj.Shape, obj))
            elif hasattr(sel, "Shape") and not sel.Shape.isNull():
                shapes.append(sel.Shape)

            for sh in shapes:
                if isinstance(sh, Part.Edge):
                    raw_edges.append(sh)
                elif isinstance(sh, Part.Wire):
                    raw_edges.extend(sh.Edges)
                elif isinstance(sh, Part.Face):
                    raw_edges.extend(sh.OuterWire.Edges)
                elif hasattr(sh, "Solids") and len(sh.Solids) > 0:
                    # 立体モデルがサブ要素なしで丸ごと選択された場合は対象外とする
                    continue
                elif hasattr(sh, "Wires") and sh.Wires:
                    for w in sh.Wires:
                        raw_edges.extend(w.Edges)
                elif hasattr(sh, "Edges") and sh.Edges:
                    raw_edges.extend(sh.Edges)

        if not raw_edges:
            return []

        edge_clusters = []
        if hasattr(Part, "sortEdges"):
            try:
                edge_clusters = Part.sortEdges(raw_edges)
            except Exception:
                edge_clusters = []

        if not edge_clusters:
            try:
                edge_clusters = [Part.__sortEdges__(raw_edges)]
            except Exception:
                edge_clusters = [[e] for e in raw_edges]

        paths = []
        for cluster in edge_clusters:
            if not cluster:
                continue
            try:
                wire = Part.Wire(cluster)
                pts, is_closed = self._discretize_wire(wire, step_dist=step_dist)
                if len(pts) >= 2:
                    paths.append((pts, is_closed))
            except Exception:
                fallback_pts = []
                for e in cluster:
                    try:
                        e_pts = list(e.discretize(Distance=step_dist))
                    except Exception:
                        e_pts = [v.Point for v in e.Vertexes]
                    if not e_pts:
                        continue
                    if not fallback_pts:
                        fallback_pts.extend(e_pts)
                    else:
                        d_s = (e_pts[0] - fallback_pts[-1]).Length
                        d_e = (e_pts[-1] - fallback_pts[-1]).Length
                        if d_s <= d_e:
                            fallback_pts.extend(e_pts[1:] if d_s < 1.0 else e_pts)
                        else:
                            rev = list(reversed(e_pts))
                            fallback_pts.extend(rev[1:] if d_e < 1.0 else rev)
                if len(fallback_pts) >= 2:
                    total_l = sum(
                        (fallback_pts[k] - fallback_pts[k - 1]).Length
                        for k in range(1, len(fallback_pts))
                    )
                    closed = total_l > step_dist and (fallback_pts[0] - fallback_pts[-1]).Length <= 5.0
                    paths.append((fallback_pts, closed))

        return paths

    def _build_arc_table(self, discrete_pts, is_closed):
        """重複点を除去し、累積道のり（弧長）テーブルを構築する"""
        clean_pts = [discrete_pts[0]]
        cum_s = [0.0]

        for pt in discrete_pts[1:]:
            d = (pt - clean_pts[-1]).Length
            if d > 1e-4:
                clean_pts.append(pt)
                cum_s.append(cum_s[-1] + d)

        if is_closed and len(clean_pts) >= 3:
            gap = (clean_pts[0] - clean_pts[-1]).Length
            if gap > 1e-4:
                clean_pts.append(clean_pts[0])
                cum_s.append(cum_s[-1] + gap)
            else:
                clean_pts[-1] = clean_pts[0]

        return clean_pts, cum_s

    def _point_at_arc(self, clean_pts, cum_s, target_s):
        """累積弧長 target_s に対応する路線上の位置 (seg_idx, seg_t, point) を返す"""
        total_s = cum_s[-1]
        if target_s <= 0.0:
            return 0, 0.0, clean_pts[0]
        if target_s >= total_s:
            return len(clean_pts) - 2, 1.0, clean_pts[-1]

        for i in range(len(cum_s) - 1):
            if cum_s[i] <= target_s <= cum_s[i + 1]:
                seg_len = cum_s[i + 1] - cum_s[i]
                t = (target_s - cum_s[i]) / seg_len if seg_len > 1e-9 else 0.0
                pt = clean_pts[i] + (clean_pts[i + 1] - clean_pts[i]) * t
                return i, t, pt

        return len(clean_pts) - 2, 1.0, clean_pts[-1]

    def find_chord_intersection(self, clean_pts, cum_s, start_idx, start_t, curr_s, curr_p, target_r):
        """
        現在位置 (start_idx, start_t) より前方のみを走査し、
        弦長が target_r に到達する最初の交点 (seg_idx, seg_t, arc_s, point) を返す。
        """
        for i in range(start_idx, len(clean_pts) - 1):
            p1 = clean_pts[i]
            p2 = clean_pts[i + 1]
            v = p2 - p1
            a = v.dot(v)
            if a < 1e-9:
                continue

            t_min = (start_t + 1e-7) if i == start_idx else 0.0
            if t_min > 1.0:
                continue

            w = p1 - curr_p
            b = 2.0 * w.dot(v)
            c = w.dot(w) - target_r * target_r
            disc = b * b - 4.0 * a * c
            if disc < 0.0:
                continue

            sqrt_d = math.sqrt(disc)
            t_candidates = sorted([(-b - sqrt_d) / (2.0 * a), (-b + sqrt_d) / (2.0 * a)])

            for t_raw in t_candidates:
                if t_min <= t_raw <= 1.0 + 1e-7:
                    t = min(max(t_raw, 0.0), 1.0)
                    hit_s = cum_s[i] + (cum_s[i + 1] - cum_s[i]) * t
                    # 弦長が target_r であれば弧長差 (hit_s - curr_s) も必ず target_r 以上となる
                    if (hit_s - curr_s) < target_r * 0.98:
                        continue
                    hit_pt = p1 + v * t
                    return i, t, hit_s, hit_pt

        return None

    def _find_equal_span_midpoint(self, clean_pts, cum_s, prev_state, target_end_pt):
        """
        端数調整用：1つ前のコーン位置 prev_state から終端までの【前方区間のみ】を対象に、
        「手前スパンの弦長 == 奥スパンの弦長」となる等長分割点を算出する（逆走・別区間ワープ防止）。
        """
        prev_idx, prev_t, prev_s, prev_p = prev_state
        total_arc = cum_s[-1]

        # 始点と終点がほぼ一致するような特殊な折り返しでは残弧長の2等分点へフォールバック
        if (target_end_pt - prev_p).Length < 10.0:
            mid_s = (prev_s + total_arc) * 0.5
            m_idx, m_t, m_p = self._point_at_arc(clean_pts, cum_s, mid_s)
            return m_idx, m_t, mid_s, m_p

        def span_diff(pt):
            return (pt - prev_p).Length - (target_end_pt - pt).Length

        for i in range(prev_idx, len(clean_pts) - 1):
            p1_raw = clean_pts[i]
            p2 = clean_pts[i + 1]
            t_low = prev_t if i == prev_idx else 0.0
            t_high = 1.0
            if t_low >= t_high - 1e-9:
                continue

            q1 = p1_raw + (p2 - p1_raw) * t_low
            q2 = p2
            f1 = span_diff(q1)
            f2 = span_diff(q2)

            if f1 <= 0.0 <= f2:
                a_t, b_t = t_low, t_high
                for _ in range(16):
                    m_t = (a_t + b_t) * 0.5
                    m_pt = p1_raw + (p2 - p1_raw) * m_t
                    if span_diff(m_pt) < 0.0:
                        a_t = m_t
                    else:
                        b_t = m_t
                best_t = (a_t + b_t) * 0.5
                best_pt = p1_raw + (p2 - p1_raw) * best_t
                best_s = cum_s[i] + (cum_s[i + 1] - cum_s[i]) * best_t
                return i, best_t, best_s, best_pt

        mid_s = (prev_s + total_arc) * 0.5
        m_idx, m_t, m_p = self._point_at_arc(clean_pts, cum_s, mid_s)
        return m_idx, m_t, mid_s, m_p

    def calc_step_points(self, discrete_pts, std_pitch, min_pitch, is_closed=False):
        """
        開曲線・閉曲線の両方に対応したコーン配置座標を計算し (points, closed_loop) を返す。
        """
        if not discrete_pts or len(discrete_pts) < 2:
            return [], False

        clean_pts, cum_s = self._build_arc_table(discrete_pts, is_closed)
        if len(clean_pts) < 2 or cum_s[-1] < 1.0:
            return [], False

        total_arc = cum_s[-1]

        # --- A. 閉曲線（敷地境界・矩形スケッチ・円など） ---
        if is_closed:
            first_hit = self.find_chord_intersection(
                clean_pts, cum_s, 0, 0.0, 0.0, clean_pts[0], std_pitch
            )
            # 全体の径が std_pitch 未満の小ループ（小円・小矩形）は外周を均等分割して囲む
            if first_hit is None or total_arc <= std_pitch * 2.0:
                n_div = max(3, int(math.ceil(total_arc / std_pitch)))
                pts_loop = [
                    self._point_at_arc(clean_pts, cum_s, total_arc * k / float(n_div))[2]
                    for k in range(n_div)
                ]
                return pts_loop, True

            states = [(0, 0.0, 0.0, clean_pts[0])]
            start_pt = clean_pts[0]

            while True:
                curr_idx, curr_t, curr_s, curr_p = states[-1]
                rem_arc = total_arc - curr_s

                if rem_arc <= std_pitch + 1.0:
                    rem_chord = (start_pt - curr_p).Length
                    if rem_chord < min_pitch and len(states) >= 3:
                        states.pop()
                        mid_state = self._find_equal_span_midpoint(
                            clean_pts, cum_s, states[-1], start_pt
                        )
                        states.append(mid_state)
                    break

                hit = self.find_chord_intersection(
                    clean_pts, cum_s, curr_idx, curr_t, curr_s, curr_p, std_pitch
                )
                if hit is None:
                    rem_chord = (start_pt - curr_p).Length
                    if rem_chord < min_pitch and len(states) >= 3:
                        states.pop()
                        mid_state = self._find_equal_span_midpoint(
                            clean_pts, cum_s, states[-1], start_pt
                        )
                        states.append(mid_state)
                    break

                _, _, next_s, next_p = hit
                # 始点とほぼ同位置に到達した場合は重複コーンを置かずにループを閉じる
                if (total_arc - next_s) < 15.0 and (start_pt - next_p).Length < 15.0:
                    break

                states.append(hit)
                if len(states) > 100000:
                    break

            return [st[3] for st in states], (len(states) >= 3)

        # --- B. 開曲線（道路線形・ポリライン・一般曲線） ---
        states = [(0, 0.0, 0.0, clean_pts[0])]
        end_pt = clean_pts[-1]
        last_seg = len(clean_pts) - 2

        while True:
            curr_idx, curr_t, curr_s, curr_p = states[-1]
            rem_arc = total_arc - curr_s

            if rem_arc <= std_pitch + 1.0:
                rem_chord = (end_pt - curr_p).Length
                if rem_chord < 10.0:
                    if len(states) == 1:
                        states.append((last_seg, 1.0, total_arc, end_pt))
                    else:
                        states[-1] = (last_seg, 1.0, total_arc, end_pt)
                elif rem_chord < min_pitch and len(states) >= 2:
                    states.pop()
                    mid_state = self._find_equal_span_midpoint(
                        clean_pts, cum_s, states[-1], end_pt
                    )
                    states.append(mid_state)
                    states.append((last_seg, 1.0, total_arc, end_pt))
                else:
                    states.append((last_seg, 1.0, total_arc, end_pt))
                break

            hit = self.find_chord_intersection(
                clean_pts, cum_s, curr_idx, curr_t, curr_s, curr_p, std_pitch
            )
            if hit is None:
                rem_chord = (end_pt - curr_p).Length
                if rem_chord < min_pitch and len(states) >= 2:
                    states.pop()
                    mid_state = self._find_equal_span_midpoint(
                        clean_pts, cum_s, states[-1], end_pt
                    )
                    states.append(mid_state)
                    states.append((last_seg, 1.0, total_arc, end_pt))
                elif rem_chord >= 10.0 or len(states) == 1:
                    states.append((last_seg, 1.0, total_arc, end_pt))
                break

            _, _, next_s, next_p = hit
            if (total_arc - next_s) < 15.0 and (end_pt - next_p).Length < 10.0:
                states.append((last_seg, 1.0, total_arc, end_pt))
                break

            states.append(hit)
            if len(states) > 100000:
                break

        return [st[3] for st in states], False

    def create_single_cone(self, cone_h, base_w):
        base_h = cone_h * 0.045
        wall_t = 3.0

        base_box = Part.makeBox(base_w, base_w, base_h)
        base_box.translate(FreeCAD.Vector(-base_w / 2.0, -base_w / 2.0, 0))

        r_bottom = base_w * 0.36
        r_top = r_bottom * 0.15
        cone_height = cone_h - base_h

        outer_cone = Part.makeCone(r_bottom, r_top, cone_height, FreeCAD.Vector(0, 0, base_h))
        inner_cone = Part.makeCone(
            r_bottom - wall_t, max(0.5, r_top - wall_t),
            cone_height + 2.0, FreeCAD.Vector(0, 0, base_h - 1.0)
        )
        cone_body = outer_cone.cut(inner_cone)

        tape_h = cone_height * 0.22
        tape_z = base_h + cone_height * 0.45
        t_ratio = (tape_z - base_h) / cone_height
        r_tape_bot = r_bottom - (r_bottom - r_top) * t_ratio
        r_tape_top = r_bottom - (r_bottom - r_top) * (t_ratio + (tape_h / cone_height))
        tape_ring = Part.makeCone(
            r_tape_bot + 0.8, r_tape_top + 0.8, tape_h, FreeCAD.Vector(0, 0, tape_z)
        )

        cone_body = cone_body.fuse(tape_ring)
        center_hole = Part.makeCylinder(
            r_bottom - wall_t, base_h + 2.0, FreeCAD.Vector(0, 0, -1.0)
        )
        base_box = base_box.cut(center_hole)

        return base_box.fuse(cone_body).removeSplitter()

    def create_fast_bar(self, bar_len, bar_dia=34.0):
        bar_r = bar_dia / 2.0
        ring_outer_r = bar_r * 2.5
        ring_inner_r = bar_r * 1.8
        ring_thick = bar_r * 0.8

        main_bar = Part.makeCylinder(
            bar_r, bar_len, FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(1, 0, 0)
        )

        def make_ring_hook(pos_x):
            outer_c = Part.makeCylinder(
                ring_outer_r, ring_thick,
                FreeCAD.Vector(pos_x, 0, -ring_thick / 2.0), FreeCAD.Vector(0, 0, 1)
            )
            inner_c = Part.makeCylinder(
                ring_inner_r, ring_thick + 2.0,
                FreeCAD.Vector(pos_x, 0, -ring_thick / 2.0 - 1.0), FreeCAD.Vector(0, 0, 1)
            )
            return outer_c.cut(inner_c)

        ring_l = make_ring_hook(0.0)
        ring_r = make_ring_hook(bar_len)
        return Part.makeCompound([main_bar, ring_l, ring_r])

    def _calc_bar_rotation(self, vec):
        """逆向き(-X)や勾配区間でもコーンバー両端のリングが水平を保つ回転姿勢を算出"""
        horiz_len = math.hypot(vec.x, vec.y)
        yaw_deg = math.degrees(math.atan2(vec.y, vec.x))
        pitch_deg = -math.degrees(math.atan2(vec.z, horiz_len))
        rot_yaw = FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), yaw_deg)
        rot_pitch = FreeCAD.Rotation(FreeCAD.Vector(0, 1, 0), pitch_deg)
        return rot_yaw.multiply(rot_pitch)

    def Activated(self):
        lang = get_language()
        doc = FreeCAD.activeDocument()
        if not doc:
            msg = (
                "アクティブなドキュメントがありません。"
                if lang == "日本語"
                else "No active document found."
            )
            QtWidgets.QMessageBox.warning(
                None, translate_text("エラー", lang), translate_text(msg, lang)
            )
            return

        sel_objs = FreeCADGui.Selection.getSelectionEx()
        paths = self.extract_discrete_paths(sel_objs, step_dist=50.0)

        if not paths:
            msg = (
                "画面上で配置の基準となる『線（DWG/DXF/スケッチ/閉曲線など）』を選択してから実行してください。"
                if lang == "日本語"
                else "Please select a line, sketch, or closed curve first."
            )
            QtWidgets.QMessageBox.warning(
                None, translate_text("選択エラー", lang), translate_text(msg, lang)
            )
            return

        d = AlignColorConeDialog(FreeCADGui.getMainWindow())
        if d.exec_() != QtWidgets.QDialog.Accepted:
            return
        vals = d.get_values()

        std_pitch = vals["std_pitch"]
        min_pitch = vals["min_pitch"]
        cone_h = vals["cone_h"]
        base_w = vals["base_w"]
        make_bar = vals["make_bar"]

        planned_paths = []
        total_cones = 0
        for pts, is_closed in paths:
            step_pts, loop_flag = self.calc_step_points(
                pts, std_pitch, min_pitch, is_closed=is_closed
            )
            if len(step_pts) >= 2:
                planned_paths.append((step_pts, loop_flag))
                total_cones += len(step_pts)

        if total_cones < 2:
            msg = (
                "選択された線分が短すぎるため、整列配置できませんでした。"
                if lang == "日本語"
                else "The selected curve is too short to place cones."
            )
            QtWidgets.QMessageBox.warning(None, translate_text("エラー", lang), msg)
            return

        doc.openTransaction("AlignColorCones")
        bar_count = 0
        total_dist_mm = 0.0

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("沿線カラーコーン整列配置", lang),
                    initial_text=translate_text("配置ポイントを非同期計算中...", lang)
                )

                grp = doc.addObject("App::DocumentObjectGroup", "Cone_Array_Group")
                cone_base_shape = self.create_single_cone(cone_h, base_w)
                bar_z_pos = cone_h * 0.82

                placed_cones = 0

                for path_pts, loop_flag in planned_paths:
                    n_pts = len(path_pts)

                    # 1. カラーコーンの配置
                    for pt in path_pts:
                        placed_cones += 1
                        pct = int(placed_cones / float(total_cones) * 88.0)
                        msg_text = (
                            f"カラーコーン・バーを配置中 ({placed_cones}/{total_cones})..."
                            if lang == "日本語"
                            else f"Placing Cone/Bar ({placed_cones}/{total_cones})..."
                        )
                        bar.update(pct, msg_text)

                        c_obj = doc.addObject("Part::Feature", f"Aligned_Cone_{placed_cones}")
                        c_obj.Shape = cone_base_shape.copy()
                        c_obj.Placement.Base = pt
                        c_obj.ViewObject.ShapeColor = (0.95, 0.25, 0.08)
                        grp.addObject(c_obj)

                    # 2. スパン集計とコーンバーの配置（閉曲線は最終点→始点も接続）
                    bar_pairs = [(i - 1, i) for i in range(1, n_pts)]
                    if loop_flag and n_pts >= 3:
                        bar_pairs.append((n_pts - 1, 0))

                    for idx_a, idx_b in bar_pairs:
                        p_start = path_pts[idx_a] + FreeCAD.Vector(0, 0, bar_z_pos)
                        p_end = path_pts[idx_b] + FreeCAD.Vector(0, 0, bar_z_pos)
                        vec = p_end - p_start
                        span_len = vec.Length
                        total_dist_mm += span_len

                        if make_bar and span_len > 1.0:
                            bar_count += 1
                            bar_shape = self.create_fast_bar(span_len)
                            bar_obj = doc.addObject("Part::Feature", f"Aligned_Bar_{bar_count}")
                            bar_obj.Shape = bar_shape

                            rot = self._calc_bar_rotation(vec)
                            bar_obj.Placement = FreeCAD.Placement(p_start, rot)
                            bar_obj.ViewObject.ShapeColor = (0.95, 0.80, 0.10)
                            grp.addObject(bar_obj)

                bar.update(96, translate_text("画面表示を更新中...", lang))
                doc.commitTransaction()
                doc.recompute()
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().fitAll()

            total_dist_m = total_dist_mm / 1000.0
            if lang == "日本語":
                res_title = "配置完了レポート"
                res_msg = (
                    f"カラーコーンの整列配置が完了しました！\n\n"
                    f"・対象路線数: {len(planned_paths)} 路線\n"
                    f"・総延長: {total_dist_m:.2f} m ({total_dist_mm:,.1f} mm)\n"
                    f"・カラーコーン: {total_cones} 個\n"
                    f"・コーンバー: {bar_count} 本"
                )
            else:
                res_title = "Placement Report"
                res_msg = (
                    f"Color cone alignment completed!\n\n"
                    f"・Target Paths: {len(planned_paths)}\n"
                    f"・Total Extension: {total_dist_m:.2f} m ({total_dist_mm:,.1f} mm)\n"
                    f"・Color Cones: {total_cones} pcs\n"
                    f"・Cone Bars: {bar_count} pcs"
                )

            QtWidgets.QMessageBox.information(None, res_title, res_msg)

        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"Cone alignment error: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"An error occurred during creation:\n{str(e)}"
                if lang == "English"
                else f"生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)


FreeCADGui.addCommand('Construction_AlignColorCone', Tool_AlignColorCone())
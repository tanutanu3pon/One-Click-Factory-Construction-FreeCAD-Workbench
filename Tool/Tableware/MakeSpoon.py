# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeSpoon.py
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets, QtGui, QtCore
import Core.Cutlery as Cutlery
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language, tr as _t
from Core.Tidy import tidy


# 種類ごとの初めの寸法: 幅, 長さ, 深さ, 肉厚, 柄の長さ, 柄の幅, 柄の厚み
KINDS = (None, Cutlery.BABY_SPOON, Cutlery.RENGE, Cutlery.ICE_SPOON)
PRESETS = ((40.0, 60.0, 10.0, 1.5, 120.0, 8.0, 3.0), (25.0, 36.0, 5.0, 2.2, 95.0, 15.0, 9.0), (44.0, 66.0, 14.0, 2.6, 85.0, 19.0, 3.0), (27.0, 40.0, 3.0, 2.2, 85.0, 15.0, 7.0))


def kind_names():
    return [_t("ふつうのスプーン", "Regular spoon"), _t("赤ちゃん用スプーン", "Baby spoon"), _t("レンゲ", "Chinese soup spoon"), _t("アイス用スプーン", "Ice cream spoon")]


def kind_note(index):
    """種類の説明"""
    return (_t("大きさを自由に決められる、基本の形です。", "The basic shape. Choose any size."),
            _t("小さく浅い皿と、小さな手でもにぎりやすい太い柄です。角はすべて丸くなります。", "A small, shallow bowl and a thick handle that is easy for small hands to hold. All edges are rounded."),
            _t("底が平らで、置いても安定します。柄はみぞの形で、ななめに立ち上がります。", "The flat bottom keeps it steady on the table. The grooved handle rises at an angle."),
            _t("先が四角めで浅く、カップの底や角まですくえます。かたく凍ったアイスは、少し溶かしてからすくってください。", "A shallow bowl with a squarish tip that reaches the bottom and corners of a cup. Let hard-frozen ice cream soften a little first."))[index]


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


class SpoonDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(SpoonDialog, self).__init__(parent)
        self.setWindowTitle("スプーン工場：【ステップ1】皿の形状")
        self.resize(380, 220)

        layout = QtWidgets.QFormLayout(self)

        self.combo_kind = QtWidgets.QComboBox()
        self.combo_kind.addItems(kind_names())
        self.lbl_kind = QtWidgets.QLabel()
        self.lbl_kind.setWordWrap(True)
        layout.addRow("<b>" + _t("種類:", "Type:") + "</b>", self.combo_kind)
        layout.addRow(self.lbl_kind)

        self.spin_width = QtWidgets.QDoubleSpinBox()
        self.spin_width.setRange(5.0, 500.0)
        self.spin_width.setValue(40.0)
        self.spin_width.setSuffix(" mm")

        self.spin_length = QtWidgets.QDoubleSpinBox()
        self.spin_length.setRange(5.0, 500.0)
        self.spin_length.setValue(60.0)
        self.spin_length.setSuffix(" mm")

        self.spin_depth = QtWidgets.QDoubleSpinBox()
        self.spin_depth.setRange(1.0, 100.0)
        self.spin_depth.setValue(10.0)
        self.spin_depth.setSuffix(" mm")

        self.spin_wall = QtWidgets.QDoubleSpinBox()
        self.spin_wall.setRange(0.5, 10.0)
        self.spin_wall.setValue(1.5)
        self.spin_wall.setSuffix(" mm")

        layout.addRow("<b>皿の幅 (X方向):</b>", self.spin_width)
        layout.addRow("<b>皿の長さ (Y方向):</b>", self.spin_length)
        layout.addRow("<b>皿の深さ (Z方向):</b>", self.spin_depth)
        layout.addRow("<b>皿の肉厚 (厚み):</b>", self.spin_wall)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)
        self.combo_kind.currentIndexChanged.connect(self.pick_kind)
        self.pick_kind()

    def pick_kind(self, *_args):
        """種類に合わせて、寸法の初めの値を入れる"""
        index = self.combo_kind.currentIndex()
        for box, value in zip((self.spin_width, self.spin_length, self.spin_depth, self.spin_wall), PRESETS[index]):
            box.setValue(value)
        self.lbl_kind.setText(kind_note(index))

    def get_values(self):
        return {
            "kind": self.combo_kind.currentIndex(),
            "width": float(self.spin_width.value()),
            "length": float(self.spin_length.value()),
            "depth": float(self.spin_depth.value()) * 2.0,  # 楕円体の全高。皿はその下半分
            "wall": float(self.spin_wall.value()),
        }


class HandleDialog(TranslatedDialog):
    def __init__(self, parent=None, kind=0):
        super(HandleDialog, self).__init__(parent)
        self.setWindowTitle("スプーン工場：【ステップ2】柄と仕上げ")
        self.resize(380, 210)

        layout = QtWidgets.QFormLayout(self)

        self.spin_h_length = QtWidgets.QDoubleSpinBox()
        self.spin_h_length.setRange(10.0, 1000.0)
        self.spin_h_length.setValue(PRESETS[kind][4])
        self.spin_h_length.setSuffix(" mm")

        self.spin_h_width = QtWidgets.QDoubleSpinBox()
        self.spin_h_width.setRange(2.0, 50.0)
        self.spin_h_width.setValue(PRESETS[kind][5])
        self.spin_h_width.setSuffix(" mm")

        self.spin_h_thick = QtWidgets.QDoubleSpinBox()
        self.spin_h_thick.setRange(1.0, 30.0)
        self.spin_h_thick.setValue(PRESETS[kind][6])
        self.spin_h_thick.setSuffix(" mm")

        self.spin_fillet = QtWidgets.QDoubleSpinBox()
        self.spin_fillet.setRange(0.0, 5.0)
        self.spin_fillet.setValue(0.5)
        self.spin_fillet.setSingleStep(0.1)
        self.spin_fillet.setSuffix(" mm")

        layout.addRow("<b>柄の長さ:</b>", self.spin_h_length)
        layout.addRow("柄の根本の幅（太さ）:" if kind == 0 else _t("柄のいちばん広い幅:", "Widest part of the handle:"), self.spin_h_width)
        layout.addRow("柄の厚み:", self.spin_h_thick)
        layout.addRow(QtWidgets.QLabel("<hr>"))
        if kind == 0:
            layout.addRow("<b>【仕上げ】口が触れるフチの角丸(R):</b>", self.spin_fillet)
            layout.addRow(QtWidgets.QLabel("<font color='gray'>※柄には角丸を適用しません</font>"))
        else:
            notes = [_t("角は、柄もふくめてすべて丸くなります。", "All edges are rounded, including the handle."), Cutlery.food_note()]
            if KINDS[kind] == Cutlery.BABY_SPOON:
                notes.insert(1, Cutlery.baby_note())
            lbl_note = QtWidgets.QLabel("<br>".join(notes))
            lbl_note.setWordWrap(True)
            layout.addRow(lbl_note)
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def get_values(self):
        return {
            "h_length": float(self.spin_h_length.value()),
            "h_width": float(self.spin_h_width.value()),
            "h_thick": float(self.spin_h_thick.value()),
            "fillet": float(self.spin_fillet.value()),
        }


class Tool_MakeSpoon:
    def GetResources(self):
        icon_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "icons", "spoon.png"
        ).replace("\\", "/")
        return {
            "Pixmap": icon_path,
            "MenuText": "スプーンの作成",
            "ToolTip": "スプーンを作ります。ふつうのスプーンのほか、赤ちゃん用スプーン、レンゲ、アイス用スプーンを選べます"
        }

    def _safe_remove_splitter(self, shape):
        try:
            cleaned = tidy(shape)
            if cleaned and not cleaned.isNull() and cleaned.Solids:
                return cleaned
        except Exception:
            pass
        return shape

    def _apply_rim_fillet(self, shape, fillet_r, wall, y_min_filter=None):
        """Z=0 付近の口が触れるフチエッジへ安全にフィレットを適用する"""
        if fillet_r <= 0.0:
            return shape, True

        safe_max = min(fillet_r, wall * 0.45)
        if safe_max < 0.05:
            return shape, True

        top_edges = []
        for e in shape.Edges:
            bb = e.BoundBox
            if abs(bb.ZMax) < 0.02 and abs(bb.ZMin) < 0.02:
                if y_min_filter is None or bb.YMax >= y_min_filter:
                    top_edges.append(e)

        if not top_edges:
            return shape, False

        for scale in (1.0, 0.7, 0.45):
            r_try = safe_max * scale
            if r_try < 0.05:
                continue
            try:
                res = shape.makeFillet(r_try, top_edges)
                if res and not res.isNull() and res.Solids:
                    return res, True
            except Exception:
                continue

        return shape, False

    def _build_seamless_handle(self, width, length, depth, wall, h_length, h_width, h_thick):
        """
        皿の肉厚内部へ滑らかに潜り込み、裏面（外壁）から絶対に飛び出さない柄ソリッドと
        外壁クリッピング基準位置 (y_enter) を返す。
        """
        rx = width * 0.5
        ry = length * 0.5
        rz = depth * 0.5
        rx_in = max(0.5, rx - wall)
        ry_in = max(0.5, ry - wall)

        # 柄の根元半幅を皿の幅に対して安全な範囲へクランプ
        w_n = min(h_width * 0.5, rx * 0.65)
        w_t = max(w_n, (h_width * 1.5) * 0.5)
        w_embed = max(0.4, w_n * 0.55)

        def z_outer(x_val, y_val):
            term = 1.0 - (x_val / rx) ** 2 - (y_val / ry) ** 2
            return -rz * math.sqrt(max(0.0, term))

        def z_inner(x_val, y_val):
            term = 1.0 - (x_val / rx_in) ** 2 - (y_val / ry_in) ** 2
            return wall - rz * math.sqrt(max(0.0, term))

        # 柄の左右端 (x = w_n) における皿の外縁・内縁のY座標
        y_outer_side = -ry * math.sqrt(max(0.05, 1.0 - (w_n / rx) ** 2))
        term_in = 1.0 - (w_n / rx_in) ** 2 - (wall / rz) ** 2
        if term_in > 0.05:
            y_inner_side = -ry_in * math.sqrt(term_in)
        else:
            y_inner_side = y_outer_side + wall

        # 柄の上面が Z=0 を通過する接続基準位置
        y_join = y_inner_side

        # 埋め込み長さは皿の肉厚内で確実に完結する控えめな範囲に留める
        embed_len = max(wall * 2.2, min(ry * 0.16, 4.5))
        y_embed = min(-ry * 0.25, y_join + embed_len)
        if y_embed <= y_join + 0.5:
            y_embed = y_join + max(1.0, wall)

        def width_at_y(y_val):
            """上面シルエットにおける任意Y位置での実際の柄半幅を返す"""
            if y_val >= y_outer_side:
                span = max(0.1, (y_embed + 2.0) - y_outer_side)
                t_w = max(0.0, min(1.0, (y_val - y_outer_side) / span))
                return w_n + (w_embed - w_n) * t_w
            span_h = max(0.1, h_length + (y_outer_side - (y_join - h_length)))
            t_w = max(0.0, min(1.0, (y_outer_side - y_val) / span_h))
            return w_n + (w_t - w_n) * t_w

        # 柄本体側のS字ベジェ曲線（人間工学カーブ）
        table_z = -rz
        t0 = FreeCAD.Vector(0.0, y_join, 0.0)
        t1 = FreeCAD.Vector(0.0, y_join - h_length * 0.25, h_length * 0.15)
        t2 = FreeCAD.Vector(0.0, y_join - h_length * 0.70, table_z + h_thick)
        t3 = FreeCAD.Vector(0.0, y_join - h_length, table_z + h_thick)

        orig_top = Part.BezierCurve()
        orig_top.setPoles([t0, t1, t2, t3])

        # 埋め込み区間 (y_embed -> y_join) を密にサンプリングし、BSplineの暴れを防ぐ
        n_embed = 6
        wall_safe = max(0.40, wall * 0.42)
        top_samples = []
        for k in range(n_embed):
            frac = k / float(n_embed)  # 0.0 (先端) -> <1.0 (接続部手前)
            yk = y_embed + (y_join - y_embed) * frac
            wk = width_at_y(yk)
            zo = z_outer(wk, yk)
            zi = z_inner(wk, yk)
            # 埋め込み先端ほど皿の肉厚内へ静かに潜り、接続部で Z=0 に滑らかに合流
            # 内壁よりわずかに上へ届かせることで後段の inner_cavity トリムで完全ツライチになる
            zt_target = zi + max(0.25, wall * 0.30)
            zt = zt_target * (1.0 - frac) + 0.0 * frac
            zt = min(-0.08 * (1.0 - frac), max(zo + wall * 0.75, zt))
            top_samples.append(FreeCAD.Vector(0.0, yk, zt))

        n_handle_pts = 20
        for i in range(n_handle_pts + 1):
            u = i / float(n_handle_pts)
            top_samples.append(orig_top.value(u))

        curve_top = Part.BSplineCurve()
        curve_top.interpolate(top_samples)
        edge_top = curve_top.toShape()

        # 下面カーブの生成
        neck_thick = min(h_thick, max(wall * 1.0, rz * 0.55))
        bot_samples = []
        total_pts = len(top_samples)

        for idx, pt in enumerate(top_samples):
            # 埋め込み区間: 外壁曲面より明確に上側（肉厚内部）を密になぞる
            if idx < n_embed:
                yk = pt.y
                wk = width_at_y(yk) + 0.25
                zo = z_outer(wk, yk)
                # 皿の外壁より wall_safe 以上内側を厳守しつつ、上面との最小厚みも保つ
                zb = max(zo + wall_safe, pt.z - neck_thick)
                zb = min(zb, pt.z - max(0.35, wall * 0.35))
                bot_samples.append(FreeCAD.Vector(0.0, yk, zb))
                continue

            if idx == total_pts - 1:
                bot_samples.append(FreeCAD.Vector(0.0, pt.y, table_z))
                continue

            p_prev = top_samples[idx - 1]
            p_next = top_samples[idx + 1]
            ty = p_next.y - p_prev.y
            tz = p_next.z - p_prev.z
            tlen = math.hypot(ty, tz)
            if tlen > 1e-9:
                ny = -tz / tlen
                nz = ty / tlen
            else:
                ny, nz = 0.0, -1.0

            dist_from_join = max(0.0, y_join - pt.y)
            blend = min(1.0, dist_from_join / max(1.0, h_length * 0.25))
            local_t = neck_thick + (h_thick - neck_thick) * blend

            tail_blend = max(
                0.0, min(1.0, (dist_from_join - h_length * 0.65) / max(1.0, h_length * 0.35))
            )
            eff_ny = ny * (1.0 - tail_blend)
            eff_nz = nz * (1.0 - tail_blend) + (-1.0) * tail_blend
            nlen = math.hypot(eff_ny, eff_nz)
            if nlen > 1e-9:
                eff_ny /= nlen
                eff_nz /= nlen

            by = pt.y + eff_ny * local_t
            bz = pt.z + eff_nz * local_t

            # 皿の外壁領域内に入る点は外壁曲面より内側へクランプ
            if by > y_outer_side:
                wk = width_at_y(by) + 0.25
                zo = z_outer(wk, by)
                min_safe_z = zo + wall_safe
                if bz < min_safe_z:
                    bz = min_safe_z

            bz = min(bz, pt.z - max(0.40, wall * 0.35))
            bot_samples.append(FreeCAD.Vector(0.0, by, bz))

        # Y座標が単調減少しているか微調整（BSplineの折り返し防止）
        for i in range(1, len(bot_samples)):
            if bot_samples[i].y >= bot_samples[i - 1].y - 0.12:
                bot_samples[i] = FreeCAD.Vector(
                    0.0, bot_samples[i - 1].y - 0.12, bot_samples[i].z
                )

        # 柄の下面左右エッジが皿外壁(outer_ellipse)の内側へ完全に入る基準Y位置 (y_enter) を特定
        # これより +Y 側（皿中央側）では outer_ellipse 外側を完全クリップして裏面のいぼを100%防ぐ
        y_enter = None
        for pt in reversed(bot_samples):
            if pt.y >= y_outer_side:
                wk = width_at_y(pt.y)
                if pt.z >= z_outer(wk, pt.y) + 0.05:
                    y_enter = pt.y
                    break
        if y_enter is None:
            y_enter = min(y_embed - 0.3, y_join + wall * 0.5)

        bot_rev = list(reversed(bot_samples))
        curve_bottom = Part.BSplineCurve()
        curve_bottom.interpolate(bot_rev)
        edge_bottom = curve_bottom.toShape()

        edge_tail = Part.makeLine(top_samples[-1], bot_samples[-1])
        edge_neck = Part.makeLine(bot_samples[0], top_samples[0])

        side_wire = Part.Wire([edge_top, edge_tail, edge_bottom, edge_neck])
        side_face = Part.Face(side_wire)

        max_w = max(w_t, w_n) * 2.5 + 4.0
        side_solid = side_face.extrude(FreeCAD.Vector(max_w, 0.0, 0.0))
        side_solid.translate(FreeCAD.Vector(-max_w * 0.5, 0.0, 0.0))

        # 上からのシルエット（皿の内部では幅を絞って外壁からさらに遠ざける）
        y_tail = y_join - h_length
        y_emb_ext = y_embed + 2.0
        y_tail_ext = y_tail - 2.0

        poly_pts = [
            FreeCAD.Vector(-w_embed, y_emb_ext, 0.0),
            FreeCAD.Vector(w_embed, y_emb_ext, 0.0),
            FreeCAD.Vector(w_n, y_outer_side, 0.0),
            FreeCAD.Vector(w_t, y_tail_ext, 0.0),
            FreeCAD.Vector(-w_t, y_tail_ext, 0.0),
            FreeCAD.Vector(-w_n, y_outer_side, 0.0),
            FreeCAD.Vector(-w_embed, y_emb_ext, 0.0),
        ]
        top_poly = Part.makePolygon(poly_pts)
        top_face = Part.Face(Part.Wire(top_poly))

        sbb = side_solid.BoundBox
        z_min = sbb.ZMin - 10.0
        z_height = (sbb.ZMax - sbb.ZMin) + 20.0
        top_solid = top_face.extrude(FreeCAD.Vector(0.0, 0.0, z_height))
        top_solid.translate(FreeCAD.Vector(0.0, 0.0, z_min))

        return side_solid.common(top_solid), y_enter

    def _make_special(self, doc, bowl, handle):
        """赤ちゃん用・レンゲ・アイス用。断面を並べて、角のない1つの形にする"""
        p = dict(handle, kind=KINDS[bowl["kind"]], width=bowl["width"], length=bowl["length"], depth=bowl["depth"] / 2.0, wall=bowl["wall"])
        name = kind_names()[bowl["kind"]]
        bad = Cutlery.check(p)
        if bad:
            QtWidgets.QMessageBox.warning(None, _t("エラー", "Error"), bad)
            return
        doc.openTransaction("CreateCompleteSpoon")
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=name, initial_text=_t("形を計算しています...", "Calculating the shape..."))
                shape = Cutlery.body(p)
                bar.update(90)
                color = {Cutlery.BABY_SPOON: (0.98, 0.80, 0.50), Cutlery.RENGE: (0.94, 0.94, 0.92), Cutlery.ICE_SPOON: (0.62, 0.80, 0.90)}[p["kind"]]
                Cutlery.put(doc, "CompleteSpoon", name, shape, color)
                doc.commitTransaction()
                doc.recompute()
                bar.update(100, _t("完了しました", "Done"))
        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"Spoon creation error: {str(e)}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(f"作成できませんでした。\n{e}", f"Could not create it.\n{e}"))
            return
        if FreeCADGui.activeView():
            FreeCADGui.activeView().viewAxometric()
            FreeCADGui.activeView().fitAll()

    def Activated(self):
        lang = get_language()
        main_win = FreeCADGui.getMainWindow()
        d_bowl = SpoonDialog(parent=main_win)
        if _exec_dialog(d_bowl) != QtWidgets.QDialog.Accepted:
            return
        vals_bowl = d_bowl.get_values()

        d_handle = HandleDialog(parent=main_win, kind=vals_bowl["kind"])
        if _exec_dialog(d_handle) != QtWidgets.QDialog.Accepted:
            return
        vals_handle = d_handle.get_values()

        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("SpoonDesign")
        if KINDS[vals_bowl["kind"]]:
            self._make_special(doc, vals_bowl, vals_handle)
            return

        width = vals_bowl["width"]
        length = vals_bowl["length"]
        depth = vals_bowl["depth"]
        wall = vals_bowl["wall"]

        h_length = vals_handle["h_length"]
        h_width = vals_handle["h_width"]
        h_thick = vals_handle["h_thick"]
        fillet_r = vals_handle["fillet"]

        if width <= wall * 2.2 or length <= wall * 2.2 or depth <= wall * 2.2:
            QtWidgets.QMessageBox.warning(
                None,
                translate_text("エラー", lang),
                translate_text("肉厚が大きすぎるため、内側をくり抜くスペースがありません。", lang)
            )
            return

        doc.openTransaction("CreateCompleteSpoon")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("スプーン製造ライン", lang),
                    initial_text=translate_text("皿のベース形状を計算中...", lang)
                )

                base_sphere = Part.makeSphere(1.0)

                mat_base = FreeCAD.Matrix()
                mat_base.scale(width * 0.5, length * 0.5, depth * 0.5)
                outer_ellipse = base_sphere.transformGeometry(mat_base)

                mat_inner = FreeCAD.Matrix()
                mat_inner.scale((width - wall * 2.0) * 0.5, (length - wall * 2.0) * 0.5, depth * 0.5)
                inner_ellipse = base_sphere.transformGeometry(mat_inner)
                inner_ellipse.translate(FreeCAD.Vector(0.0, 0.0, wall))

                hollow_bowl = outer_ellipse.cut(inner_ellipse)

                box_size = max(width, length, depth) + 40.0
                cutter_box = Part.makeBox(box_size, box_size, box_size)
                cutter_box.translate(FreeCAD.Vector(-box_size * 0.5, -box_size * 0.5, 0.0))
                raw_bowl = hollow_bowl.cut(cutter_box)

                # 皿の内側くぼみ空間（Z <= +0.01 のみ）
                cavity_cap = Part.makeBox(box_size, box_size, box_size)
                cavity_cap.translate(FreeCAD.Vector(-box_size * 0.5, -box_size * 0.5, -box_size + 0.01))
                inner_cavity = inner_ellipse.common(cavity_cap)

                bar.update(35, translate_text("皿と滑らかに繋がるS字柄を生成中...", lang))
                handle_solid, y_enter = self._build_seamless_handle(
                    width, length, depth, wall, h_length, h_width, h_thick
                )

                bar.update(55, translate_text("皿の内面・裏面からのはみ出しを完全トリム中...", lang))
                # 1. 皿の内側くぼみへ食い込んだ柄を除去
                try:
                    trimmed_handle = handle_solid.cut(inner_cavity)
                    if not trimmed_handle or trimmed_handle.isNull() or not trimmed_handle.Solids:
                        trimmed_handle = handle_solid
                except Exception:
                    trimmed_handle = handle_solid

                # 2. y_enter より皿の中央側 (Y >= y_enter, Z <= 0) で皿の外壁より外へ出た突起を完全除去
                try:
                    under_bowl_box = Part.makeBox(box_size, box_size, box_size)
                    under_bowl_box.translate(FreeCAD.Vector(-box_size * 0.5, y_enter, -box_size))
                    forbidden_outer = under_bowl_box.cut(outer_ellipse)
                    clipped = trimmed_handle.cut(forbidden_outer)
                    if clipped and not clipped.isNull() and clipped.Solids:
                        trimmed_handle = clipped
                except Exception:
                    pass

                bar.update(72, translate_text("皿と柄をシームレスに一体化中...", lang))
                fused_raw = raw_bowl.fuse(trimmed_handle)
                fused_raw = self._safe_remove_splitter(fused_raw)

                # 結合後に皿の内面を再トリム（微細なブーリアンバリ防止）
                try:
                    clean_fused = fused_raw.cut(inner_cavity)
                    if clean_fused and not clean_fused.isNull() and clean_fused.Solids:
                        fused_raw = self._safe_remove_splitter(clean_fused)
                except Exception:
                    pass

                final_shape = fused_raw

                if fillet_r > 0.0:
                    bar.update(86, translate_text("口が触れるフチを滑らかに加工中...", lang))
                    filleted, ok = self._apply_rim_fillet(
                        final_shape, fillet_r, wall, y_min_filter=-(length * 0.5) - 1.0
                    )
                    if ok:
                        final_shape = filleted
                    else:
                        # フォールバック: 先に皿のフチを丸めてからトリム済み柄を結合
                        filleted_bowl, ok_b = self._apply_rim_fillet(raw_bowl, fillet_r, wall)
                        if ok_b:
                            try:
                                fb_shape = filleted_bowl.fuse(trimmed_handle)
                                fb_shape = self._safe_remove_splitter(fb_shape)
                                if fb_shape and not fb_shape.isNull() and fb_shape.Solids:
                                    final_shape = fb_shape
                            except Exception:
                                pass

                bar.update(95, translate_text("FreeCADへ登録中...", lang))
                obj = doc.addObject("Part::Feature", "CompleteSpoon")
                obj.Shape = final_shape
                if hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                    obj.ViewObject.ShapeColor = (0.5, 0.45, 0.4)
                    obj.ViewObject.DisplayMode = "Shaded"
                    try:
                        obj.ViewObject.Deviation = 0.15
                    except Exception:
                        pass

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了しました！", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().fitAll()
                FreeCADGui.activeView().viewRight()

        except Exception as e:
            FreeCAD.Console.PrintError(f"Spoon creation error: {str(e)}\n")
            err_title = _t("エラー", "Error")
            err_msg = (
                _t(f"生成中にエラーが発生しました:\n{str(e)}", f"An error occurred during creation:\n{str(e)}")
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass


FreeCADGui.addCommand("Ring_MakeSpoon", Tool_MakeSpoon())
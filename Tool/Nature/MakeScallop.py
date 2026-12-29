# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Nature/MakeScallop.py
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text, resolve_icon_path
from Core.Language import get_language


def _exec_dialog(dlg):
    """PySide2 / PySide6 両対応のモーダルダイアログ実行ヘルパー"""
    fn = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
    return fn()


def _is_valid_solid(shape):
    if shape is None or shape.isNull():
        return False
    solids = getattr(shape, "Solids", None) or []
    return len(solids) > 0 and sum(max(0.0, abs(s.Volume)) for s in solids) > 1e-4


def _ensure_positive_solid(shape):
    if shape is None or shape.isNull():
        return shape
    try:
        if shape.Volume < 0.0:
            shape = shape.copy()
            shape.reverse()
    except Exception:
        pass
    return shape


def _safe_remove_splitter(shape):
    try:
        cleaned = shape.removeSplitter()
        if _is_valid_solid(cleaned):
            return cleaned
    except Exception:
        pass
    return shape


def _fuse_solids_safe(parts):
    """複数ソリッドを体積欠損ガード付きで安全に単一ソリッドへ統合"""
    valid = [_ensure_positive_solid(p) for p in parts if _is_valid_solid(p)]
    if not valid:
        raise RuntimeError(translate_text("有効なソリッドパーツを生成できませんでした。", get_language()))
    if len(valid) == 1:
        return valid[0]

    base = valid[0]
    rest = valid[1:]
    min_vol = max(p.Volume for p in valid) * 0.90

    for tol in (0.0, 1e-3, 1e-2):
        try:
            cand = base.multiFuse(rest, tol) if tol > 0.0 else base.multiFuse(rest)
            cand = _ensure_positive_solid(cand)
            if _is_valid_solid(cand) and cand.Volume >= min_vol:
                return _safe_remove_splitter(cand)
        except Exception:
            continue

    acc = base
    leftovers = []
    for p in rest:
        merged = False
        for tol in (None, 1e-3, 1e-2):
            try:
                cand = acc.fuse(p, tol) if tol is not None else acc.fuse(p)
                cand = _ensure_positive_solid(cand)
                if _is_valid_solid(cand) and cand.Volume >= acc.Volume * 0.92:
                    acc = cand
                    merged = True
                    break
            except Exception:
                continue
        if not merged:
            leftovers.append(p)

    if leftovers:
        return Part.makeCompound([acc] + leftovers)
    return _safe_remove_splitter(acc)


class ScallopDialog(TranslatedDialog):
    """ホタテ貝（完全水密ソリッド）設計ダイアログ"""
    def __init__(self, parent=None):
        super(ScallopDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("3D Scallop Shell Generator" if is_en else "ホタテ貝の作成")
        self.resize(440, 380)

        layout = QtWidgets.QFormLayout(self)

        self.spin_size = QtWidgets.QDoubleSpinBox()
        self.spin_size.setRange(20.0, 300.0)
        self.spin_size.setSingleStep(5.0)
        self.spin_size.setDecimals(1)
        self.spin_size.setValue(85.0)
        self.spin_size.setSuffix(" mm")

        self.combo_mode = QtWidgets.QComboBox()
        self.combo_mode.addItems([
            "二枚貝・完全ソリッド型 (閉じたホタテ・中まで100%中実)",
            "二枚貝・半開き型 (上下2枚＋真珠・各殻完全ソリッド)",
            "トレイ型 (単殻・上向きお椀 / 小物入れ向け)",
            "置物シェル型 (単殻・波型背面が上向き)"
        ])

        self.spin_ribs = QtWidgets.QSpinBox()
        self.spin_ribs.setRange(9, 19)
        self.spin_ribs.setSingleStep(2)
        self.spin_ribs.setValue(13)
        self.spin_ribs.setSuffix(" 本" if not is_en else " ribs")

        self.spin_open = QtWidgets.QDoubleSpinBox()
        self.spin_open.setRange(15.0, 65.0)
        self.spin_open.setSingleStep(5.0)
        self.spin_open.setDecimals(0)
        self.spin_open.setValue(35.0)
        self.spin_open.setSuffix(" °")

        self.chk_pearl = QtWidgets.QCheckBox(
            "Place a pearl inside (for Half-open / Tray modes)"
            if is_en
            else "内側に真珠（パール）を一体造形する (半開き/トレイ用)"
        )
        self.chk_pearl.setChecked(False)

        self.chk_flat_base = QtWidgets.QCheckBox(
            "Flatten bottom slightly for stable placement / 3D printing"
            if is_en
            else "底面をわずかに平らにして自立・3Dプリントしやすくする"
        )
        self.chk_flat_base.setChecked(True)

        self.combo_color = QtWidgets.QComboBox()
        self.combo_color.addItems([
            "パールホワイト (定番ホタテ)",
            "シェルピンク (桜貝風)",
            "サンドベージュ (ナチュラル)",
            "コーラルオレンジ",
            "アクアブルー"
        ])

        self.combo_mode.currentIndexChanged.connect(self._on_mode_changed)
        self._on_mode_changed(0)

        layout.addRow(
            "<b>Shell Width / Size:</b>" if is_en else "<b>貝の大きさ (最大幅):</b>",
            self.spin_size
        )
        layout.addRow(
            "<b>Shell Style:</b>" if is_en else "<b>ホタテのスタイル:</b>",
            self.combo_mode
        )
        layout.addRow(
            "<b>Number of Ribs:</b>" if is_en else "<b>放射リブの本数:</b>",
            self.spin_ribs
        )
        layout.addRow(
            "<b>Opening Angle (Half-open):</b>" if is_en else "<b>二枚貝の開き角度:</b>",
            self.spin_open
        )
        layout.addRow("", self.chk_pearl)
        layout.addRow("", self.chk_flat_base)
        layout.addRow(
            "<b>Color:</b>" if is_en else "<b>カラー:</b>",
            self.combo_color
        )
        layout.addRow(QtWidgets.QLabel("<hr>"))

        btn_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        btn_box.accepted.connect(self.accept)
        btn_box.rejected.connect(self.reject)
        layout.addRow(btn_box)

    def _on_mode_changed(self, idx):
        self.spin_open.setEnabled(idx == 1)
        can_pearl = (idx in (1, 2))
        self.chk_pearl.setEnabled(can_pearl)
        if not can_pearl:
            self.chk_pearl.setChecked(False)
        elif idx == 1:
            self.chk_pearl.setChecked(True)

    def get_values(self):
        return {
            "size": float(self.spin_size.value()),
            "mode": int(self.combo_mode.currentIndex()),
            "n_ribs": int(self.spin_ribs.value()),
            "open_deg": float(self.spin_open.value()),
            "with_pearl": bool(self.chk_pearl.isChecked()),
            "flat_base": bool(self.chk_flat_base.isChecked()),
            "color_idx": int(self.combo_color.currentIndex()),
        }


class Tool_MakeScallop:
    def GetResources(self):
        icon_path = resolve_icon_path(
            __file__, "scallop.png", "scallop.jpg", fallback="snail.png"
        )
        return {
            "Pixmap": icon_path,
            "MenuText": "ホタテ貝の作成",
            "ToolTip": "滑らかな波型リブを備えた完全水密ソリッドのホタテ貝（閉じた二枚貝・半開き・トレイ）を生成します",
        }

    def _build_nurbs_solid_from_grids(self, p_top, p_bot):
        """
        上下2枚の2次元点群グリッド (n_t+1) x (n_u+1) から、
        6枚の滑らかなNURBS面を縫い合わせて100%水密なソリッドを生成する。
        """
        s_top = Part.BSplineSurface()
        s_top.interpolate(p_top)
        s_bot = Part.BSplineSurface()
        s_bot.interpolate(p_bot)

        f_top = s_top.toShape()
        f_bot = s_bot.toShape()

        u0_t, u1_t, v0_t, v1_t = s_top.bounds()
        u0_b, u1_b, v0_b, v1_b = s_bot.bounds()

        border_pairs = [
            (s_top.uIso(u0_t).toShape(), s_bot.uIso(u0_b).toShape()),
            (s_top.uIso(u1_t).toShape(), s_bot.uIso(u1_b).toShape()),
            (s_top.vIso(v0_t).toShape(), s_bot.vIso(v0_b).toShape()),
            (s_top.vIso(v1_t).toShape(), s_bot.vIso(v1_b).toShape()),
        ]

        side_faces = []
        for (et, eb) in border_pairs:
            side_faces.append(Part.makeRuledSurface(et, eb))

        comp = Part.makeCompound([f_top, f_bot] + side_faces)
        comp.sewShape()
        sewn_shells = getattr(comp, "Shells", None) or []

        if len(sewn_shells) == 1 and sewn_shells[0].isClosed():
            solid = _ensure_positive_solid(Part.makeSolid(sewn_shells[0]))
            if _is_valid_solid(solid):
                return solid

        raise RuntimeError(translate_text("NURBSシェルの水密ソリッド化に失敗しました。", get_language()))

    def _build_tri_solid_from_grids(self, p_top, p_bot):
        """万一NURBS縫い合わせが失敗したときの100%確実な三角形閉ソリッドフォールバック"""
        nt = len(p_top) - 1
        nu = len(p_top[0]) - 1
        faces = []

        def _add_tri(a, b, c):
            try:
                f = Part.Face(Part.makePolygon([a, b, c, a]))
                if f.Area > 1e-7:
                    faces.append(f)
            except Exception:
                pass

        for it in range(nt):
            for iu in range(nu):
                # 上面
                a, b = p_top[it][iu], p_top[it][iu + 1]
                c, d = p_top[it + 1][iu + 1], p_top[it + 1][iu]
                _add_tri(a, b, c)
                _add_tri(a, c, d)
                # 下面（逆向き）
                a2, b2 = p_bot[it][iu], p_bot[it][iu + 1]
                c2, d2 = p_bot[it + 1][iu + 1], p_bot[it + 1][iu]
                _add_tri(a2, c2, b2)
                _add_tri(a2, d2, c2)

        # 4辺の側面を閉じる
        for iu in range(nu):
            # t = 0
            _add_tri(p_top[0][iu], p_bot[0][iu], p_bot[0][iu + 1])
            _add_tri(p_top[0][iu], p_bot[0][iu + 1], p_top[0][iu + 1])
            # t = nt
            _add_tri(p_top[nt][iu], p_top[nt][iu + 1], p_bot[nt][iu + 1])
            _add_tri(p_top[nt][iu], p_bot[nt][iu + 1], p_bot[nt][iu])

        for it in range(nt):
            # u = 0
            _add_tri(p_top[it][0], p_top[it + 1][0], p_bot[it + 1][0])
            _add_tri(p_top[it][0], p_bot[it + 1][0], p_bot[it][0])
            # u = nu
            _add_tri(p_top[it][nu], p_bot[it][nu], p_bot[it + 1][nu])
            _add_tri(p_top[it][nu], p_bot[it + 1][nu], p_top[it + 1][nu])

        comp = Part.makeCompound(faces)
        comp.sewShape()
        sewn_shells = getattr(comp, "Shells", None) or []
        if sewn_shells:
            solid = _ensure_positive_solid(Part.makeSolid(sewn_shells[0]))
            if _is_valid_solid(solid):
                return solid
        raise RuntimeError(translate_text("ホタテ貝殻のソリッド生成に失敗しました。", get_language()))

    def _make_closed_solid_from_grids(self, p_top, p_bot):
        try:
            return self._build_nurbs_solid_from_grids(p_top, p_bot)
        except Exception:
            return self._build_tri_solid_from_grids(p_top, p_bot)

    def _eval_plan_xy(self, t, u, r_max, half_ang, n_ribs):
        """正規化座標 (t, u) からホタテの扇状平面座標 (x, y) とリブ波高値 rib_shape (0..1) を返す"""
        ang = u * half_ang
        # 奇数本リブ: 中央が山、左右の端 (u=±1) が谷になり端がすっきり整う
        wave = 0.5 + 0.5 * math.cos(math.pi * n_ribs * u)
        rib_shape = wave ** 0.85

        r_base = r_max * (0.70 + 0.30 * (math.cos(0.5 * math.pi * u) ** 0.78))
        scallop_lip = 1.0 + 0.022 * rib_shape * (0.45 + 0.55 * math.cos(0.5 * math.pi * u))
        r_outer = r_base * scallop_lip

        r_min = 4.2
        r = r_min + (r_outer - r_min) * t
        return r * math.cos(ang), r * math.sin(ang), rib_shape

    def _build_clean_ears_and_umbo(self, z_center, center_thick, ear_half_w=17.2, ear_len=9.2):
        """
        ホタテの蝶番左右に広がる滑らかな「耳（翼状突起）」と丸い殻頂（ウンボ）を生成。
        薄くすっきりしたテーパー形状で、内側の真珠や空洞へ余計に突き出さない。
        """
        n_x = 6
        n_y = 14
        p_top = []
        p_bot = []

        for ix in range(n_x + 1):
            fx = ix / float(n_x)
            row_t = []
            row_b = []
            for iy in range(n_y + 1):
                fy = -1.0 + 2.0 * (iy / float(n_y))
                ay = abs(fy)

                # X方向は蝶番線 (-1.2) から本体付け根側 (+ear_len) へ自然に広がる台形カーブ
                x_back = -1.2 + 0.8 * (ay ** 1.6)
                x_front = ear_len * (1.05 - 0.34 * (ay ** 1.3))
                x = x_back + (x_front - x_back) * fx

                # Y方向は先端へ向かってわずかに広がる翼形
                y_max = ear_half_w * (0.90 + 0.10 * math.sin(0.5 * math.pi * fx))
                y = y_max * fy

                # 厚みは中央蝶番でしっかり、外端へ向かって滑らかに絞る
                half_h = 0.5 * center_thick * (0.42 + 0.58 * math.cos(0.45 * math.pi * ay))
                # ごく浅い横すじ模様を添える
                rib_subtle = 0.25 * math.sin(math.pi * fx * 2.0) * (1.0 - 0.3 * ay)
                row_t.append(FreeCAD.Vector(x, y, z_center + half_h + rib_subtle))
                row_b.append(FreeCAD.Vector(x, y, z_center - half_h - rib_subtle))
            p_top.append(row_t)
            p_bot.append(row_b)

        ear_solid = self._make_closed_solid_from_grids(p_top, p_bot)

        # 蝶番中央のコンパクトな丸み殻頂（ウンボ）
        umbo = Part.makeSphere(1.0, FreeCAD.Vector(0.0, 0.0, 0.0))
        mat = FreeCAD.Matrix()
        mat.scale(4.6, 6.2, max(2.0, center_thick * 0.62))
        umbo = umbo.transformGeometry(mat)
        umbo.translate(FreeCAD.Vector(3.4, 0.0, z_center))

        return [ear_solid, umbo]

    def _build_closed_bivalve_solid(self, n_ribs):
        """
        上下の貝殻がぴったり閉じ、中まで100%詰まった完全ソリッドの二枚貝ホタテを生成。
        """
        r_max = 50.0
        half_ang = math.radians(66.0)
        n_ribs_odd = n_ribs if (n_ribs % 2 == 1) else (n_ribs + 1)
        n_t = 14
        n_u = n_ribs_odd * 6

        dome_h_top = 10.6
        dome_h_bot = 8.4
        rib_amp = 2.35

        p_top = []
        p_bot = []

        for it in range(n_t + 1):
            t = it / float(n_t)
            dome_long = math.sin(math.pi * (t ** 0.78)) ** 0.88
            rib_t = (0.14 + 0.86 * (t ** 0.75)) * (1.0 - 0.22 * (max(0.0, (t - 0.82) / 0.18) ** 2))
            half_rim = 2.35 * (1.0 - t) + 1.05 * t

            row_t = []
            row_b = []
            for iu in range(n_u + 1):
                u = -1.0 + 2.0 * (iu / float(n_u))
                x, y, rib_shape = self._eval_plan_xy(t, u, r_max, half_ang, n_ribs_odd)
                dome_lat = max(0.0, math.cos(0.5 * math.pi * u)) ** 0.52
                lat_rib = 0.22 + 0.78 * math.cos(0.45 * math.pi * u)

                # 上面は常に +half_rim 以上、下面は常に -half_rim 以下 -> 絶対に自己交差しない
                z_top = half_rim + (dome_h_top * dome_long * dome_lat) + (rib_amp * rib_t * lat_rib * rib_shape)
                z_bot = -half_rim - (dome_h_bot * dome_long * dome_lat) - (rib_amp * 0.85 * rib_t * lat_rib * rib_shape)

                row_t.append(FreeCAD.Vector(x, y, z_top))
                row_b.append(FreeCAD.Vector(x, y, z_bot))
            p_top.append(row_t)
            p_bot.append(row_b)

        body = self._make_closed_solid_from_grids(p_top, p_bot)
        ears = self._build_clean_ears_and_umbo(z_center=0.0, center_thick=4.6)
        return _fuse_solids_safe([body] + ears)

    def _build_single_valve_solid(self, n_ribs, dome_h=10.8, rib_amp=2.15, base_thick=3.8):
        """
        1枚の完全水密ソリッドホタテ貝殻（凸面が +Z、凹面が -Z、蝶番が原点付近、先端が +X）を生成。
        """
        r_max = 50.0
        half_ang = math.radians(66.0)
        n_ribs_odd = n_ribs if (n_ribs % 2 == 1) else (n_ribs + 1)
        n_t = 14
        n_u = n_ribs_odd * 6

        p_top = []
        p_bot = []

        for it in range(n_t + 1):
            t = it / float(n_t)
            dome_long = math.sin(math.pi * (t ** 0.80)) ** 0.88
            rib_t = (0.14 + 0.86 * (t ** 0.78)) * (1.0 - 0.18 * (max(0.0, (t - 0.85) / 0.15) ** 2))
            thick = max(2.2, base_thick * (1.16 - 0.34 * (t ** 1.1)))

            row_t = []
            row_b = []
            for iu in range(n_u + 1):
                u = -1.0 + 2.0 * (iu / float(n_u))
                x, y, rib_shape = self._eval_plan_xy(t, u, r_max, half_ang, n_ribs_odd)
                dome_lat = max(0.0, math.cos(0.5 * math.pi * u)) ** 0.55
                lat_rib = 0.22 + 0.78 * math.cos(0.45 * math.pi * u)

                z_dome = dome_h * dome_long * dome_lat
                z_rib = rib_amp * rib_t * lat_rib * rib_shape
                z_out = z_dome + z_rib
                # 内側表面も緩やかな波を残しつつ、全点で確実に thick 以上の肉厚を確保
                z_in = z_dome + (z_rib * 0.38) - thick

                row_t.append(FreeCAD.Vector(x, y, z_out))
                row_b.append(FreeCAD.Vector(x, y, z_in))
            p_top.append(row_t)
            p_bot.append(row_b)

        body = self._make_closed_solid_from_grids(p_top, p_bot)
        hinge_z_mid = -0.5 * (base_thick * 1.16)
        ears = self._build_clean_ears_and_umbo(z_center=hinge_z_mid, center_thick=base_thick * 0.92)
        valve = _fuse_solids_safe([body] + ears)
        return valve, r_max, half_ang, n_ribs_odd, hinge_z_mid

    def _flatten_bottom_safe(self, shape, cut_depth=1.4):
        """底面をごくわずかに水平カットしてガタつかず自立させる"""
        bb = shape.BoundBox
        cut_w = max(bb.XLength, bb.YLength) + 30.0
        cut_h = cut_depth + 10.0
        box = Part.makeBox(
            cut_w,
            cut_w,
            cut_h,
            FreeCAD.Vector(bb.XMin - 15.0, bb.YMin - 15.0, bb.ZMin + cut_depth - cut_h),
        )
        try:
            res = _ensure_positive_solid(shape.cut(box))
            if _is_valid_solid(res) and res.Volume >= shape.Volume * 0.85:
                return _safe_remove_splitter(res)
        except Exception:
            pass
        return shape

    def create_scallop(self, vals, lang="日本語"):
        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("ScallopDesign")
        doc.openTransaction("CreateScallop")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("ホタテ貝の作成", lang),
                    initial_text=translate_text("滑らかな波型NURBS曲面を計算中...", lang),
                )

                mode = vals["mode"]
                n_ribs = vals["n_ribs"]
                open_deg = vals["open_deg"]

                if mode == 0:
                    # 二枚貝・完全ソリッド型（上下の貝殻が閉じて中まで100%中実）
                    bar.update(35, translate_text("閉じた完全ソリッドホタテを生成中...", lang))
                    shell_shape = self._build_closed_bivalve_solid(n_ribs)
                else:
                    dome_h = 10.8
                    rib_amp = 2.15
                    base_thick = 3.8

                    bar.update(25, translate_text("水密ソリッドの貝殻を生成中...", lang))
                    valve_base, r_max, half_ang, n_ribs_odd, hinge_z_mid = self._build_single_valve_solid(
                        n_ribs, dome_h, rib_amp, base_thick
                    )

                    parts_to_fuse = []
                    if mode == 2:
                        # トレイ型（単殻・上向きお椀）
                        tray = valve_base.copy()
                        tray.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0), 180.0)
                        parts_to_fuse.append(tray)
                    elif mode == 3:
                        # 置物シェル型（単殻・波型背面が上向き）
                        parts_to_fuse.append(valve_base)
                    else:
                        # 半開き二枚貝型（上下とも完全水密ソリッド＋すっきりした蝶番）
                        bar.update(50, translate_text("上下2枚のソリッド殻を蝶番で連結中...", lang))
                        lower = valve_base.copy()
                        lower.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(1.0, 0.0, 0.0), 180.0)
                        hinge_z_world = -hinge_z_mid

                        upper = valve_base.copy()
                        # 蝶番中心を lower と同じ高さに揃えてから Y軸周りに開く
                        upper.translate(FreeCAD.Vector(0.0, 0.0, hinge_z_world - hinge_z_mid))
                        upper.rotate(
                            FreeCAD.Vector(0.0, 0.0, hinge_z_world),
                            FreeCAD.Vector(0.0, 1.0, 0.0),
                            -open_deg,
                        )

                        # 蝶番軸をスマートに繋ぐ細いヒンジピン（内側にはみ出さない）
                        hinge_len = 24.0
                        hinge = Part.makeCylinder(
                            base_thick * 0.58,
                            hinge_len,
                            FreeCAD.Vector(0.4, -0.5 * hinge_len, hinge_z_world),
                            FreeCAD.Vector(0.0, 1.0, 0.0),
                        )
                        parts_to_fuse.extend([lower, upper, hinge])

                    # 真珠（パール）オプション（半開き／トレイ型）
                    if vals["with_pearl"] and mode in (1, 2):
                        bar.update(66, translate_text("内側に真珠を配置中...", lang))
                        t_p = 0.45
                        px, py, rib_p = self._eval_plan_xy(t_p, 0.0, r_max, half_ang, n_ribs_odd)
                        dome_long_p = math.sin(math.pi * (t_p ** 0.80)) ** 0.88
                        rib_t_p = 0.14 + 0.86 * (t_p ** 0.78)
                        thick_p = base_thick * (1.16 - 0.34 * (t_p ** 1.1))
                        z_in_p = dome_h * dome_long_p + (rib_amp * rib_t_p * rib_p * 0.38) - thick_p
                        z_inner_surf = -z_in_p

                        r_pearl = 7.2
                        pearl = Part.makeSphere(
                            r_pearl,
                            FreeCAD.Vector(px, py, z_inner_surf + r_pearl * 0.70),
                        )
                        parts_to_fuse.append(pearl)

                    bar.update(76, translate_text("パーツを単一ソリッドへ統合中...", lang))
                    shell_shape = _fuse_solids_safe(parts_to_fuse)

                # 自立安定用の底面フラット仕上げ
                if vals["flat_base"]:
                    bar.update(86, translate_text("底面をわずかにフラット仕上げ中...", lang))
                    shell_shape = self._flatten_bottom_safe(shell_shape, cut_depth=1.4)

                bar.update(93, translate_text("指定サイズへスケーリング・配置中...", lang))
                target_size = max(15.0, float(vals["size"]))
                bb = shell_shape.BoundBox
                cur_w = max(bb.XLength, bb.YLength)
                if cur_w > 1e-6:
                    sc = target_size / cur_w
                    if abs(sc - 1.0) > 1e-4:
                        mat = FreeCAD.Matrix()
                        mat.scale(sc, sc, sc)
                        shell_shape = shell_shape.transformGeometry(mat)

                bb2 = shell_shape.BoundBox
                shell_shape.translate(
                    FreeCAD.Vector(
                        -0.5 * (bb2.XMin + bb2.XMax),
                        -0.5 * (bb2.YMin + bb2.YMax),
                        -bb2.ZMin,
                    )
                )

                colors = [
                    (0.95, 0.93, 0.89),  # パールホワイト
                    (0.94, 0.78, 0.78),  # シェルピンク
                    (0.87, 0.79, 0.65),  # サンドベージュ
                    (0.92, 0.52, 0.36),  # コーラルオレンジ
                    (0.68, 0.85, 0.90),  # アクアブルー
                ]
                col = colors[vals["color_idx"] % len(colors)]
                mode_tags = ["SolidBivalve", "OpenBivalve", "Tray", "Shell"]
                tag = mode_tags[mode % len(mode_tags)]

                obj = doc.addObject("Part::Feature", f"Scallop_{tag}_{int(round(target_size))}mm")
                obj.Shape = shell_shape

                vo = getattr(obj, "ViewObject", None)
                if vo is not None:
                    vo.ShapeColor = col
                    vo.DisplayMode = "Shaded"
                    try:
                        vo.Deviation = 0.04
                    except Exception:
                        pass

                doc.recompute()
                doc.commitTransaction()
                committed = True
                bar.update(100, translate_text("完了", lang))

            if FreeCADGui.activeView():
                FreeCADGui.activeView().viewAxometric()
                FreeCADGui.activeView().fitAll()

        except Exception as e:
            FreeCAD.Console.PrintError(f"MakeScallop error: {e}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create scallop shell:\n{e}"
                if lang == "English"
                else f"ホタテ貝の生成中にエラーが発生しました:\n{e}"
            )
            QtWidgets.QMessageBox.critical(None, err_title, err_msg)
        finally:
            if not committed:
                try:
                    doc.abortTransaction()
                except Exception:
                    pass

    def Activated(self):
        lang = get_language()
        dlg = ScallopDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()
        self.create_scallop(vals, lang=lang)


FreeCADGui.addCommand("Ring_MakeScallop", Tool_MakeScallop())
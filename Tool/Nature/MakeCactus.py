# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Nature/MakeCactus.py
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


class CactusDialog(TranslatedDialog):
    """サボテン設計ダイアログ"""
    def __init__(self, parent=None):
        super(CactusDialog, self).__init__(parent)
        lang = get_language()
        is_en = (lang == "English")

        self.setWindowTitle("3D Cactus Generator" if is_en else "サボテンの作成")
        self.resize(430, 380)

        layout = QtWidgets.QFormLayout(self)

        self.spin_height = QtWidgets.QDoubleSpinBox()
        self.spin_height.setRange(25.0, 250.0)
        self.spin_height.setSingleStep(5.0)
        self.spin_height.setDecimals(1)
        self.spin_height.setValue(80.0)
        self.spin_height.setSuffix(" mm")

        self.combo_type = QtWidgets.QComboBox()
        self.combo_type.addItems([
            "玉サボテン (キンシャチ風・丸型ひねりリブ)",
            "柱サボテン (サグアロ風・腕付きフォルム)",
            "ウチワサボテン (平たいパッド多段型)"
        ])

        self.spin_ribs = QtWidgets.QSpinBox()
        self.spin_ribs.setRange(6, 16)
        self.spin_ribs.setValue(10)
        self.spin_ribs.setSuffix(" 本" if not is_en else " ribs")

        self.spin_twist = QtWidgets.QDoubleSpinBox()
        self.spin_twist.setRange(0.0, 90.0)
        self.spin_twist.setSingleStep(10.0)
        self.spin_twist.setDecimals(0)
        self.spin_twist.setValue(30.0)
        self.spin_twist.setSuffix(" °")

        self.chk_pot = QtWidgets.QCheckBox(
            "Include terracotta-style planter pot"
            if is_en
            else "植木鉢（ポット）と一体化する (OFFで本体のみ)"
        )
        self.chk_pot.setChecked(True)

        self.chk_flower = QtWidgets.QCheckBox(
            "Add a small cactus blossom on top"
            if is_en
            else "てっぺんに小さな花を咲かせる"
        )
        self.chk_flower.setChecked(True)

        self.combo_color = QtWidgets.QComboBox()
        self.combo_color.addItems([
            "サボテングリーン (定番)",
            "ディープフォレスト (深緑)",
            "パステルミント (北欧風)",
            "オリーブグリーン",
            "ホワイトセラミック (インテリア風)"
        ])

        self.combo_type.currentIndexChanged.connect(self._on_type_changed)
        self._on_type_changed(0)

        layout.addRow(
            "<b>Overall Height:</b>" if is_en else "<b>全体の大きさ (全高):</b>",
            self.spin_height
        )
        layout.addRow(
            "<b>Cactus Species:</b>" if is_en else "<b>サボテンの種類:</b>",
            self.combo_type
        )
        layout.addRow(
            "<b>Number of Ribs:</b>" if is_en else "<b>リブ（ひだ）の本数:</b>",
            self.spin_ribs
        )
        layout.addRow(
            "<b>Spiral Twist Angle:</b>" if is_en else "<b>ひねり角度 (玉/柱):</b>",
            self.spin_twist
        )
        layout.addRow("", self.chk_pot)
        layout.addRow("", self.chk_flower)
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

    def _on_type_changed(self, idx):
        is_ribbed = (idx in (0, 1))
        self.spin_ribs.setEnabled(is_ribbed)
        self.spin_twist.setEnabled(is_ribbed)
        if idx == 1 and self.spin_twist.value() > 20.0:
            self.spin_twist.setValue(0.0)
        elif idx == 0 and self.spin_twist.value() == 0.0:
            self.spin_twist.setValue(30.0)

    def get_values(self):
        return {
            "height": float(self.spin_height.value()),
            "species": int(self.combo_type.currentIndex()),
            "n_ribs": int(self.spin_ribs.value()),
            "twist_deg": float(self.spin_twist.value()),
            "with_pot": bool(self.chk_pot.isChecked()),
            "with_flower": bool(self.chk_flower.isChecked()),
            "color_idx": int(self.combo_color.currentIndex()),
        }


class Tool_MakeCactus:
    def GetResources(self):
        icon_path = resolve_icon_path(
            __file__, "cactus.png", "cactus.jpg", fallback="donguri.png"
        )
        return {
            "Pixmap": icon_path,
            "MenuText": "サボテンの作成",
            "ToolTip": "玉サボテン・柱サボテン・ウチワサボテンを植木鉢や花オプション付きで生成します",
        }

    def _make_rib_wire_on_frame(self, center, u_vec, v_vec, base_r, n_ribs, rib_depth, phase_rad):
        """
        正規直交基底 (u_vec, v_vec) 上に、山がくっきり立ち谷が丸いリブ断面閉ワイヤーを生成。
        """
        pts_per_rib = 8
        n_pts = max(48, n_ribs * pts_per_rib)
        pts = []
        r_safe = max(0.35, float(base_r))

        for i in range(n_pts):
            ang = (2.0 * math.pi * i) / float(n_pts)
            # 0..1 の波を1.45乗してサボテン特有の立体的な稜線（ひだ）にする
            wave = 0.5 + 0.5 * math.cos(n_ribs * (ang - phase_rad))
            ridge = wave ** 1.45
            rad = r_safe * (1.0 - rib_depth + rib_depth * ridge)
            pt = center + (u_vec * (rad * math.cos(ang))) + (v_vec * (rad * math.sin(ang)))
            pts.append(pt)

        pts.append(pts[0])
        return Part.makePolygon(pts)

    def _build_pot_solid(self, pot_h, r_bot, r_top):
        """底面Z=0フラット・折り返し縁付きテラコッタ風植木鉢（中身詰まりの土ドーム含む）"""
        rim_h = pot_h * 0.22
        rim_r = r_top * 1.11
        soil_z = pot_h * 0.94

        pts = [
            FreeCAD.Vector(0.0,         0.0, 0.0),
            FreeCAD.Vector(r_bot,       0.0, 0.0),
            FreeCAD.Vector(r_top,       0.0, pot_h - rim_h),
            FreeCAD.Vector(rim_r,       0.0, pot_h - rim_h),
            FreeCAD.Vector(rim_r,       0.0, pot_h),
            FreeCAD.Vector(r_top * 0.92, 0.0, pot_h),
            FreeCAD.Vector(r_top * 0.86, 0.0, soil_z),
            FreeCAD.Vector(r_top * 0.45, 0.0, soil_z + 1.2),
            FreeCAD.Vector(0.0,         0.0, soil_z + 1.8),
            FreeCAD.Vector(0.0,         0.0, 0.0),
        ]
        face = Part.Face(Part.makePolygon(pts))
        pot = _ensure_positive_solid(
            face.revolve(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 360.0)
        )
        return pot, soil_z

    def _build_flower_solid(self, center_pos, scale=1.0):
        """サボテンのてっぺんに咲く小さな多肉の花（中心ドーム＋8枚花びら）"""
        parts = []
        r_core = 2.4 * scale
        parts.append(Part.makeSphere(r_core, FreeCAD.Vector(0.0, 0.0, 0.4 * scale)))

        # 1枚の花びら（+X方向に広がる肉厚アーモンド形）をロフト作成
        p_len = 7.2 * scale
        p_w = 2.4 * scale
        p_t = 1.25 * scale

        def _petal_sec(x, zc, hw, ht):
            pts = [
                FreeCAD.Vector(x, -hw, zc),
                FreeCAD.Vector(x, 0.0, zc + ht),
                FreeCAD.Vector(x,  hw, zc),
                FreeCAD.Vector(x, 0.0, zc - ht),
                FreeCAD.Vector(x, -hw, zc),
            ]
            return Part.makePolygon(pts)

        wires = [
            _petal_sec(0.0,          0.0,          p_w * 0.35, p_t * 0.65),
            _petal_sec(p_len * 0.42, 1.2 * scale,  p_w * 0.95, p_t * 0.90),
            _petal_sec(p_len * 0.78, 2.5 * scale,  p_w * 0.72, p_t * 0.75),
            _petal_sec(p_len * 1.00, 3.2 * scale,  p_w * 0.16, p_t * 0.30),
        ]
        base_petal = _ensure_positive_solid(Part.makeLoft(wires, True, True))

        # 外輪7枚＋内輪5枚（少し立ち上げる）
        for k in range(7):
            p = base_petal.copy()
            p.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), (360.0 / 7.0) * k)
            parts.append(p)

        for k in range(5):
            p = base_petal.copy()
            mat = FreeCAD.Matrix()
            mat.scale(0.68, 0.75, 0.95)
            p = p.transformGeometry(mat)
            p.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 1.0, 0.0), -24.0)
            p.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), (360.0 / 5.0) * k + 26.0)
            parts.append(p)

        flower = _fuse_solids_safe(parts)
        flower.translate(center_pos)
        return flower

    def _build_barrel_cactus(self, n_ribs, twist_deg, z_base):
        """玉サボテン（キンシャチ風・ひねりリブ球体）を生成"""
        h_body = 42.0
        r_max = 22.5
        twist_rad = math.radians(twist_deg)
        u_vec = FreeCAD.Vector(1.0, 0.0, 0.0)
        v_vec = FreeCAD.Vector(0.0, 1.0, 0.0)

        n_layers = 22
        wires = []
        for i in range(n_layers + 1):
            s = i / float(n_layers)
            # 底面から丸く張り出し、頂点に向かって滑らかに閉じる楕円カーブ
            ang_lat = -0.34 * math.pi + (0.832 * math.pi) * s
            z = z_base + h_body * ((math.sin(ang_lat) - math.sin(-0.34 * math.pi)) / (math.sin(0.492 * math.pi) - math.sin(-0.34 * math.pi)))
            rad = max(0.85, r_max * math.cos(ang_lat))
            # 頂点付近でリブ深さを0へ絞ることで極のシワを防止
            rib_env = math.sin(math.pi * (s ** 0.75)) ** 0.65
            rib_d = 0.22 * rib_env
            phase = twist_rad * s
            wires.append(
                self._make_rib_wire_on_frame(
                    FreeCAD.Vector(0.0, 0.0, z), u_vec, v_vec, rad, n_ribs, rib_d, phase
                )
            )

        body = _ensure_positive_solid(Part.makeLoft(wires, True, True))
        flower_pos = FreeCAD.Vector(0.0, 0.0, z_base + h_body - 1.2)
        return body, flower_pos, r_max * 0.78

    def _build_saguaro_arm(self, arm_r, l_out, r_bend, l_up, n_ribs):
        """
        主幹中心(x=0,z=0)から+Xへ出て、90度エルボカーブで+Zへ伸びて丸く閉じる柱サボテンの腕を生成。
        r_bend > arm_r * 1.45 を確保するため曲がり角内側での自己交差が絶対に起きない。
        """
        v_vec = FreeCAD.Vector(0.0, 1.0, 0.0)
        wires = []

        # 1. 水平差し込み区間 (x: 0 -> l_out)
        for j in range(3):
            f = j / 2.0
            pos = FreeCAD.Vector(l_out * f, 0.0, 0.0)
            u_vec = FreeCAD.Vector(0.0, 0.0, 1.0)
            r_here = arm_r * (0.80 + 0.14 * f)
            wires.append(self._make_rib_wire_on_frame(pos, u_vec, v_vec, r_here, n_ribs, 0.16, 0.0))

        # 2. 90度エルボ区間 (alpha: -pi/2 -> 0)
        n_arc = 7
        for j in range(1, n_arc + 1):
            frac = j / float(n_arc)
            alpha = -0.5 * math.pi + 0.5 * math.pi * frac
            ca = math.cos(alpha)
            sa = math.sin(alpha)
            pos = FreeCAD.Vector(l_out + r_bend * ca, 0.0, r_bend + r_bend * sa)
            # 進行方向 T = (-sa, 0, ca) に直交する面内法線 U = (-ca, 0, -sa)
            u_vec = FreeCAD.Vector(-ca, 0.0, -sa)
            r_here = arm_r * (0.94 + 0.06 * frac)
            wires.append(self._make_rib_wire_on_frame(pos, u_vec, v_vec, r_here, n_ribs, 0.17, 0.0))

        # 3. 垂直上昇区間 (z: r_bend -> r_bend + l_up)
        n_up = 6
        x_up = l_out + r_bend
        u_vert = FreeCAD.Vector(-1.0, 0.0, 0.0)
        for j in range(1, n_up + 1):
            frac = j / float(n_up)
            z = r_bend + l_up * frac
            r_here = arm_r * (1.00 + 0.05 * math.sin(math.pi * frac))
            wires.append(
                self._make_rib_wire_on_frame(
                    FreeCAD.Vector(x_up, 0.0, z), u_vert, v_vec, r_here, n_ribs, 0.18, 0.0
                )
            )

        # 4. 先端ドーム閉じ区間
        cap_h = arm_r * 0.92
        n_cap = 5
        for j in range(1, n_cap + 1):
            frac = j / float(n_cap)
            ang = 0.485 * math.pi * frac
            z = r_bend + l_up + cap_h * math.sin(ang)
            r_here = max(0.65, arm_r * math.cos(ang))
            rib_d = 0.18 * (math.cos(ang) ** 1.2)
            wires.append(
                self._make_rib_wire_on_frame(
                    FreeCAD.Vector(x_up, 0.0, z), u_vert, v_vec, r_here, n_ribs, rib_d, 0.0
                )
            )

        return _ensure_positive_solid(Part.makeLoft(wires, True, True))

    def _build_saguaro_cactus(self, n_ribs, twist_deg, z_base):
        """柱サボテン（サグアロ風・左右2本腕付き）を生成"""
        h_trunk = 62.0
        r_trunk = 11.2
        twist_rad = math.radians(twist_deg)
        u_vec = FreeCAD.Vector(1.0, 0.0, 0.0)
        v_vec = FreeCAD.Vector(0.0, 1.0, 0.0)

        # 主幹ロフト
        wires = []
        n_body = 14
        h_cyl = h_trunk - r_trunk * 0.95
        for i in range(n_body + 1):
            s = i / float(n_body)
            z = z_base + h_cyl * s
            rad = r_trunk * (0.90 + 0.12 * math.sin(0.85 * math.pi * s))
            wires.append(
                self._make_rib_wire_on_frame(
                    FreeCAD.Vector(0.0, 0.0, z), u_vec, v_vec, rad, n_ribs, 0.19, twist_rad * s
                )
            )

        n_cap = 5
        for j in range(1, n_cap + 1):
            frac = j / float(n_cap)
            ang = 0.485 * math.pi * frac
            z = z_base + h_cyl + (r_trunk * 0.95) * math.sin(ang)
            rad = max(0.70, r_trunk * 0.95 * math.cos(ang))
            rib_d = 0.19 * (math.cos(ang) ** 1.2)
            wires.append(
                self._make_rib_wire_on_frame(
                    FreeCAD.Vector(0.0, 0.0, z), u_vec, v_vec, rad, n_ribs, rib_d, twist_rad
                )
            )

        trunk = _ensure_positive_solid(Part.makeLoft(wires, True, True))

        # 腕のリブ本数は主幹に合わせてスリム化
        arm_ribs = max(6, min(10, n_ribs))
        # 右腕（やや高め）
        arm_r = self._build_saguaro_arm(
            arm_r=7.0, l_out=7.5, r_bend=10.8, l_up=15.0, n_ribs=arm_ribs
        )
        arm_r.translate(FreeCAD.Vector(0.0, 0.0, z_base + h_trunk * 0.36))

        # 左腕（やや低め・少し長め・わずかに角度オフセット）
        arm_l = self._build_saguaro_arm(
            arm_r=6.8, l_out=8.0, r_bend=10.5, l_up=19.5, n_ribs=arm_ribs
        )
        arm_l.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 168.0)
        arm_l.translate(FreeCAD.Vector(0.0, 0.0, z_base + h_trunk * 0.25))

        body = _fuse_solids_safe([trunk, arm_r, arm_l])
        flower_pos = FreeCAD.Vector(0.0, 0.0, z_base + h_trunk - 1.0)
        return body, flower_pos, r_trunk * 1.35

    def _build_single_pad(self, pad_h, max_w, max_t, with_dots=True):
        """ウチワサボテンの1枚の肉厚パッド（茎節）＋小さな刺座ドットを生成"""
        n_layers = 14
        n_ring = 28
        wires = []

        for i in range(n_layers + 1):
            s = i / float(n_layers)
            z = pad_h * s
            # 下端がすぼみ、中上部(s≒0.62)で一番広い「うちわ型」プロファイル
            if s < 0.01:
                w_mul = 0.26
                t_mul = 0.42
            elif s > 0.99:
                w_mul = 0.14
                t_mul = 0.18
            else:
                env_w = (s ** 0.42) * ((1.0 - s) ** 0.48) / 0.515
                w_mul = max(0.14, min(1.0, 0.22 + 0.78 * env_w))
                t_mul = max(0.18, math.sin(math.pi * (s ** 0.85)) ** 0.65)

            hw = max(0.8, 0.5 * max_w * w_mul)
            ht = max(0.6, 0.5 * max_t * t_mul)

            pts = []
            for k in range(n_ring):
                ang = (2.0 * math.pi * k) / float(n_ring)
                pts.append(FreeCAD.Vector(hw * math.cos(ang), ht * math.sin(ang), z))
            pts.append(pts[0])
            wires.append(Part.makePolygon(pts))

        pad = _ensure_positive_solid(Part.makeLoft(wires, True, True))
        if not with_dots:
            return pad

        # 表裏に控えめな刺座（小さな丸粒）を配置
        dots = []
        r_dot = max(0.65, max_t * 0.11)
        dot_grid = [
            (0.32, (-0.34, 0.34)),
            (0.54, (-0.52, 0.0, 0.52)),
            (0.75, (-0.36, 0.36)),
        ]
        for (sf, x_fracs) in dot_grid:
            z = pad_h * sf
            env_w = (sf ** 0.42) * ((1.0 - sf) ** 0.48) / 0.515
            hw = 0.5 * max_w * (0.22 + 0.78 * env_w)
            ht = 0.5 * max_t * (math.sin(math.pi * (sf ** 0.85)) ** 0.65)
            for xf in x_fracs:
                px = hw * xf
                y_surf = ht * math.sqrt(max(0.05, 1.0 - xf * xf))
                for sy in (-1.0, 1.0):
                    dots.append(
                        Part.makeSphere(r_dot, FreeCAD.Vector(px, sy * (y_surf - r_dot * 0.38), z))
                    )
        return _fuse_solids_safe([pad] + dots)

    def _build_prickly_pear(self, z_base):
        """ウチワサボテン（親＋子2枚＋孫1枚の4段構成）を生成"""
        # 親パッド（中央）
        pad_main = self._build_single_pad(32.0, 26.0, 10.5, with_dots=True)
        pad_main.translate(FreeCAD.Vector(0.0, 0.0, z_base))

        # 右子パッド
        pad_r = self._build_single_pad(24.0, 19.5, 8.6, with_dots=True)
        pad_r.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 1.0, 0.0), 26.0)
        pad_r.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), -14.0)
        pad_r.translate(FreeCAD.Vector(7.2, -0.5, z_base + 24.5))

        # 左子パッド
        pad_l = self._build_single_pad(22.0, 18.0, 8.2, with_dots=True)
        pad_l.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 1.0, 0.0), -30.0)
        pad_l.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 18.0)
        pad_l.translate(FreeCAD.Vector(-7.8, 0.6, z_base + 22.0))

        # 孫パッド（右子パッドの少し上から伸びる）
        pad_top = self._build_single_pad(16.5, 14.0, 7.0, with_dots=True)
        pad_top.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 1.0, 0.0), -12.0)
        pad_top.rotate(FreeCAD.Vector(0.0, 0.0, 0.0), FreeCAD.Vector(0.0, 0.0, 1.0), 10.0)
        pad_top.translate(FreeCAD.Vector(13.5, -1.6, z_base + 42.5))

        body = _fuse_solids_safe([pad_main, pad_r, pad_l, pad_top])
        flower_pos = FreeCAD.Vector(10.6, -1.8, z_base + 57.5)
        return body, flower_pos, 15.5

    def create_cactus(self, vals, lang="日本語"):
        doc = FreeCAD.activeDocument() or FreeCAD.newDocument("CactusDesign")
        doc.openTransaction("CreateCactus")
        committed = False

        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("サボテンの作成", lang),
                    initial_text=translate_text("サボテンの形状プロファイルを計算中...", lang),
                )

                species = vals["species"]
                n_ribs = vals["n_ribs"]
                twist_deg = vals["twist_deg"]
                with_pot = vals["with_pot"]
                with_flower = vals["with_flower"]

                pot_h = 24.0 if with_pot else 0.0
                # 鉢付き時はサボテン根元を土面より 4mm 深く差し込んで確実一体化
                z_base = (pot_h * 0.94 - 4.0) if with_pot else 0.0

                bar.update(25, translate_text("サボテン本体のソリッドを生成中...", lang))
                if species == 0:
                    cactus_body, flower_pos, pot_r_top = self._build_barrel_cactus(
                        n_ribs, twist_deg, z_base
                    )
                    tag = "Barrel"
                    flower_scale = 1.05
                elif species == 1:
                    cactus_body, flower_pos, pot_r_top = self._build_saguaro_cactus(
                        n_ribs, twist_deg, z_base
                    )
                    tag = "Saguaro"
                    flower_scale = 0.88
                else:
                    cactus_body, flower_pos, pot_r_top = self._build_prickly_pear(z_base)
                    tag = "PricklyPear"
                    flower_scale = 0.85

                parts = [cactus_body]

                if with_pot:
                    bar.update(55, translate_text("植木鉢（ポット）を生成中...", lang))
                    r_top = max(16.0, pot_r_top * 1.18)
                    r_bot = r_top * 0.72
                    pot_solid, _ = self._build_pot_solid(pot_h, r_bot, r_top)
                    parts.append(pot_solid)

                if with_flower:
                    bar.update(72, translate_text("頂点の花パーツを生成中...", lang))
                    flower_solid = self._build_flower_solid(flower_pos, scale=flower_scale)
                    parts.append(flower_solid)

                bar.update(82, translate_text("全パーツを単一ソリッドへ統合中...", lang))
                final_shape = _fuse_solids_safe(parts)

                bar.update(92, translate_text("指定サイズへスケーリング・配置中...", lang))
                target_h = max(15.0, float(vals["height"]))
                bb = final_shape.BoundBox
                if bb.ZLength > 1e-6:
                    sc = target_h / bb.ZLength
                    if abs(sc - 1.0) > 1e-4:
                        mat = FreeCAD.Matrix()
                        mat.scale(sc, sc, sc)
                        final_shape = final_shape.transformGeometry(mat)

                bb2 = final_shape.BoundBox
                final_shape.translate(
                    FreeCAD.Vector(
                        -0.5 * (bb2.XMin + bb2.XMax),
                        -0.5 * (bb2.YMin + bb2.YMax),
                        -bb2.ZMin,
                    )
                )

                colors = [
                    (0.24, 0.56, 0.30),  # サボテングリーン
                    (0.14, 0.38, 0.22),  # ディープフォレスト
                    (0.56, 0.78, 0.66),  # パステルミント
                    (0.42, 0.50, 0.24),  # オリーブグリーン
                    (0.93, 0.93, 0.91),  # ホワイトセラミック
                ]
                col = colors[vals["color_idx"] % len(colors)]

                obj = doc.addObject("Part::Feature", f"Cactus_{tag}_{int(round(target_h))}mm")
                obj.Shape = final_shape

                vo = getattr(obj, "ViewObject", None)
                if vo is not None:
                    vo.ShapeColor = col
                    vo.DisplayMode = "Shaded"
                    try:
                        vo.Deviation = 0.06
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
            FreeCAD.Console.PrintError(f"MakeCactus error: {e}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to create cactus:\n{e}"
                if lang == "English"
                else f"サボテンの生成中にエラーが発生しました:\n{e}"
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
        dlg = CactusDialog(FreeCADGui.getMainWindow())
        if _exec_dialog(dlg) != QtWidgets.QDialog.Accepted:
            return
        vals = dlg.get_values()
        self.create_cactus(vals, lang=lang)


FreeCADGui.addCommand("Ring_MakeCactus", Tool_MakeCactus())
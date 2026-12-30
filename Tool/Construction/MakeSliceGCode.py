# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/MakeSliceGCode.py
import os
import math
import FreeCAD
import FreeCADGui
import Part

from Core.QtCompat import QtWidgets, QtCore
import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language

# モードレスダイアログがGCで破棄されないようモジュールスコープで保持
_slice_dialog_window = None


def _layer_list(layers):
    """層の番号を、読みやすい長さの文にする"""
    text = ", ".join(str(n) for n in layers[:12])
    return text + (" ..." if len(layers) > 12 else "")

# 寸法表示の色 (赤 0〜1, 緑 0〜1, 青 0〜1)
RISE_COLOR = (1.0, 0.45, 0.0)      # 段が上がる区間
DIM_COLOR = (0.80, 0.08, 0.22)     # 寸法線と吹き出し
DIM_FONT_SIZE = 12
DIM_NODE_NAME = "RingSliceDimensions"


def _fmt_mm(value):
    """12.0 -> "12"、12.34 -> "12.3" のように表示用に丸める"""
    return f"{round(float(value), 1):g}"


def _path_length(pts):
    return sum((pts[i] - pts[i - 1]).Length for i in range(1, len(pts)))


def _point_on_path(pts, ratio):
    """折れ線の全長に対する割合 (0〜1) の位置を返す"""
    target = _path_length(pts) * ratio
    acc = 0.0
    for i in range(1, len(pts)):
        seg = (pts[i] - pts[i - 1]).Length
        if seg > 1e-9 and acc + seg >= target:
            return pts[i - 1] + (pts[i] - pts[i - 1]) * ((target - acc) / seg)
        acc += seg
    return pts[-1]


def _side_vector(p1, p2):
    """進行方向の右側（反時計回りの経路では外側）を向く水平な単位ベクトル"""
    dx, dy = p2.x - p1.x, p2.y - p1.y
    length = math.hypot(dx, dy)
    if length < 1e-9:
        return None
    return FreeCAD.Vector(dy / length, -dx / length, 0.0)


def _offset_path(pts, dist):
    """経路に沿った寸法線を描くため、折れ線を水平方向の外側へずらす"""
    sides = [_side_vector(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    known = [s for s in sides if s is not None]
    if not known:
        return [FreeCAD.Vector(p.x, p.y, p.z) for p in pts]
    last = known[0]
    for i, side in enumerate(sides):
        if side is None:
            sides[i] = last
        last = sides[i]

    result = []
    for i, p in enumerate(pts):
        before = sides[max(0, i - 1)]
        after = sides[min(i, len(sides) - 1)]
        mx, my = before.x + after.x, before.y + after.y
        m_len = math.hypot(mx, my)
        if m_len < 1e-6:
            mx, my, scale = after.x, after.y, 1.0
        else:
            mx, my = mx / m_len, my / m_len
            scale = min(2.0, 1.0 / max(0.5, mx * after.x + my * after.y))
        result.append(FreeCAD.Vector(p.x + mx * dist * scale, p.y + my * dist * scale, p.z))
    return result


def _arrow_lines(tip, toward, size):
    """tip を先端とし、toward の方向から来る矢印の羽根2本"""
    d = toward - tip
    if d.Length < 1e-9:
        return []
    d = d * (1.0 / d.Length)
    wing = FreeCAD.Vector(-d.y, d.x, 0.0)
    if wing.Length < 0.1:  # 縦向きの寸法線
        wing = FreeCAD.Vector(1.0, 0.0, 0.0)
    wing = wing * (1.0 / wing.Length)
    return [[tip, tip + d * size + wing * (size * 0.35)],
            [tip, tip + d * size - wing * (size * 0.35)]]


def build_rise_annotation(rise, model_size, is_en=False):
    """1か所の段上がりについて、寸法線の折れ線と文字の位置を計算する

    戻り値: (lines, labels)  lines = [[点, 点, ...], ...]  labels = [(位置, [行, ...]), ...]
    """
    lines, labels = [], []
    ramp, flat = rise["ramp_pts"], rise["flat_pts"]
    pitch = rise["next_z"] - rise["base_z"]
    dist = max(model_size * 0.035, 1.0)
    head = model_size * 0.010
    side = None

    def _add_path_dim(pts, text):
        length = _path_length(pts)
        off = _offset_path(pts, dist)
        for a, b in ((pts[0], off[0]), (pts[-1], off[-1])):
            lines.append([a, a + (b - a) * 1.25])
        lines.append(off)
        size = min(head, length * 0.25)
        lines.extend(_arrow_lines(off[0], _point_on_path(off, 0.05), size))
        lines.extend(_arrow_lines(off[-1], _point_on_path(off, 0.95), size))
        labels.append((_point_on_path(off, 0.5), [text]))

    if len(ramp) >= 2:
        _add_path_dim(ramp, _fmt_mm(rise["ramp_len"]))
    if len(flat) >= 2:
        _add_path_dim(flat, _fmt_mm(rise["flat_len"]))

    # 段差（積層ピッチ）の縦の寸法線: 次の段が始まる位置の外側に描く
    end = rise["end"]
    for pts in (flat, ramp, rise["last_seg"]):
        if len(pts) >= 2:
            side = _side_vector(pts[-2], pts[-1])
            if side is not None:
                break
    if side is None:
        side = FreeCAD.Vector(1.0, 0.0, 0.0)
    foot = FreeCAD.Vector(end.x, end.y, rise["base_z"]) + side * (dist * 2.2)
    top = FreeCAD.Vector(end.x, end.y, rise["next_z"]) + side * (dist * 2.2)
    lines.append([FreeCAD.Vector(end.x, end.y, rise["base_z"]), foot + side * (dist * 0.25)])
    lines.append([FreeCAD.Vector(end.x, end.y, rise["next_z"]), top + side * (dist * 0.25)])
    lines.append([foot, top])
    v_head = min(head, max(pitch, 0.0) * 0.3)
    lines.extend(_arrow_lines(foot, top, v_head))
    lines.extend(_arrow_lines(top, foot, v_head))
    labels.append((top + side * (dist * 1.1), [_fmt_mm(pitch)]))

    # 吹き出し: 上がる区間の中央から、外側の上へ引き出す
    if len(ramp) >= 2:
        anchor = _point_on_path(ramp, 0.5)
        c_side = _side_vector(_point_on_path(ramp, 0.45), _point_on_path(ramp, 0.55)) or side
    else:
        anchor, c_side = top - side * (dist * 2.2), side
    back = FreeCAD.Vector(c_side.y, -c_side.x, 0.0)  # 進んできた方向（色分けした区間を隠さない）
    box = (
        anchor + c_side * (model_size * 0.08) + back * (model_size * 0.20)
        + FreeCAD.Vector(0, 0, model_size * 0.16)
    )
    lines.append([anchor, box])

    layer = rise["layer"]
    z1, z2 = _fmt_mm(rise["base_z"]), _fmt_mm(rise["next_z"])

    def _with_setting(actual, setting):
        text = f"{_fmt_mm(actual)} mm"
        if abs(actual - setting) > 0.05:
            text += f" (set {_fmt_mm(setting)})" if is_en else f"（設定 {_fmt_mm(setting)}）"
        return text

    if is_en:
        rows = [f"Layer {layer} to {layer + 1}", f"Z {z1} to {z2} (+{_fmt_mm(pitch)}) mm"]
        if len(ramp) >= 2:
            rows.append("Ramp " + _with_setting(rise["ramp_len"], rise["ramp_set"]))
            rows.append("Interval " + _with_setting(rise["flat_len"], rise["flat_set"]))
    else:
        rows = [f"{layer}段目 → {layer + 1}段目", f"高さ Z {z1} → {z2} mm（+{_fmt_mm(pitch)}）"]
        if len(ramp) >= 2:
            rows.append("助走 " + _with_setting(rise["ramp_len"], rise["ramp_set"]))
            rows.append("平坦 " + _with_setting(rise["flat_len"], rise["flat_set"]))
    labels.append((box, rows))
    return lines, labels


def _make_line_node(coin, polylines, color, width):
    sep = coin.SoSeparator()
    base = coin.SoBaseColor()
    base.rgb.setValue(*color)
    style = coin.SoDrawStyle()
    style.lineWidth.setValue(width)
    pts = [(p.x, p.y, p.z) for line in polylines for p in line]
    coords = coin.SoCoordinate3()
    coords.point.setValues(0, len(pts), pts)
    line_set = coin.SoLineSet()
    line_set.numVertices.setValues(0, len(polylines), [len(line) for line in polylines])
    for node in (base, style, coords, line_set):
        sep.addChild(node)
    return sep


def _make_label_node(coin, pos, rows, color):
    """画面の向きに関係なく読める枠付きの文字（使えない環境では普通の文字）"""
    sep = coin.SoSeparator()
    move = coin.SoTranslation()
    move.translation.setValue(pos.x, pos.y, pos.z)
    sep.addChild(move)
    try:
        label = coin.SoType.fromName("SoFrameLabel").createInstance()
        label.string.setValues(0, len(rows), rows)
        label.textColor.setValue(1.0, 1.0, 1.0)
        label.backgroundColor.setValue(*color)
        label.size.setValue(DIM_FONT_SIZE)
        label.horAlignment.setValue(coin.SoImage.CENTER)
        label.vertAlignment.setValue(coin.SoImage.HALF)
        sep.addChild(label)
    except Exception:
        base = coin.SoBaseColor()
        base.rgb.setValue(*color)
        font = coin.SoFont()
        font.size.setValue(DIM_FONT_SIZE + 4)
        text = coin.SoText2()
        text.string.setValues(0, len(rows), rows)
        for node in (base, font, text):
            sep.addChild(node)
    return sep


class SliceGCodeDialog(TranslatedDialog):
    """開いたまま3Dビューを操作でき、閉じた後もスライス経路を保持できるスライサーダイアログ"""
    def __init__(self, tool_instance, doc_name, target_name, default_is_mesh=False, parent=None):
        super(SliceGCodeDialog, self).__init__(parent)
        self.tool = tool_instance
        self.doc_name = doc_name
        self.target_name = target_name
        self._orig_transparency = None

        self.setWindowTitle("建設3Dプリンタ・スライサー (ソリッド/サーフェス両対応)")
        if hasattr(QtCore.Qt, "WindowType"):
            flags = QtCore.Qt.WindowType.Window | QtCore.Qt.WindowType.WindowStaysOnTopHint
        else:
            flags = QtCore.Qt.Window | QtCore.Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)

        if hasattr(QtCore.Qt, "WidgetAttribute"):
            self.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose, True)
        else:
            self.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)

        self.resize(430, 470)
        self._record_initial_transparency()
        self._init_ui(default_is_mesh)
        self._move_to_side()

    def _get_target_obj(self):
        if not self.doc_name or self.doc_name not in FreeCAD.listDocuments():
            return None, None
        doc = FreeCAD.getDocument(self.doc_name)
        if doc is None:
            return None, None
        return doc, doc.getObject(self.target_name)

    def _record_initial_transparency(self):
        _, obj = self._get_target_obj()
        if obj is not None and hasattr(obj, "ViewObject") and obj.ViewObject is not None:
            try:
                self._orig_transparency = int(obj.ViewObject.Transparency)
            except Exception:
                self._orig_transparency = 0

    def _restore_target_transparency(self):
        if self._orig_transparency is None:
            return
        _, obj = self._get_target_obj()
        if obj is not None and hasattr(obj, "ViewObject") and obj.ViewObject is not None:
            try:
                obj.ViewObject.Transparency = self._orig_transparency
            except Exception:
                pass

    def _apply_target_transparency(self, make_translucent):
        _, obj = self._get_target_obj()
        if obj is None or not hasattr(obj, "ViewObject") or obj.ViewObject is None:
            return
        try:
            if make_translucent:
                if self._orig_transparency is None:
                    self._orig_transparency = int(obj.ViewObject.Transparency)
                if obj.ViewObject.Transparency < 60:
                    obj.ViewObject.Transparency = 65
            else:
                self._restore_target_transparency()
            FreeCADGui.updateGui()
        except Exception:
            pass

    def _move_to_side(self):
        """3Dビュー中央のモデルを隠さないよう画面右寄りに配置"""
        if self.parent():
            rect = self.parent().geometry()
            x = rect.x() + rect.width() - self.width() - 40
            y = rect.y() + 100
            self.move(max(20, x), max(40, y))

    def _init_ui(self, default_is_mesh):
        lang = get_language()
        is_en = (lang == "English")

        main_layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()

        # 対象モデルの表示と再取得ボタン
        _, target_obj = self._get_target_obj()
        target_label_str = target_obj.Label if target_obj else self.target_name

        target_row = QtWidgets.QHBoxLayout()
        self.lbl_target = QtWidgets.QLabel(f"<b>{target_label_str}</b>")
        btn_reselect = QtWidgets.QPushButton("Reselect" if is_en else "選択切替")
        btn_reselect.clicked.connect(self.on_reselect_target)
        target_row.addWidget(self.lbl_target, 1)
        target_row.addWidget(btn_reselect)
        form.addRow("<b>対象モデル:</b>", target_row)

        # データ形式の選択
        self.combo_mode = QtWidgets.QComboBox()
        self.combo_mode.addItems([
            "ソリッド (中身の詰まった3Dデータ)",
            "サーフェス・メッシュ (表面のみ / STLデータ)"
        ])
        if default_is_mesh:
            self.combo_mode.setCurrentIndex(1)
        form.addRow("<b>対象データ形式:</b>", self.combo_mode)

        # パス抽出位置の選択
        self.combo_offset = QtWidgets.QComboBox()
        self.combo_offset.addItems([
            "外壁面そのまま (モデル表面をトレース)",
            "ノズル中心オフセット (吐出幅の1/2内側)"
        ])
        form.addRow("<b>パス抽出位置:</b>", self.combo_offset)

        # スライス幅
        self.spin_width = QtWidgets.QSpinBox()
        self.spin_width.setRange(1, 500)
        self.spin_width.setValue(60)
        self.spin_width.setSuffix(" mm")
        form.addRow("<b>スライス幅 (吐出幅):</b>", self.spin_width)

        # スライス高さ
        self.spin_height = QtWidgets.QSpinBox()
        self.spin_height.setRange(1, 500)
        self.spin_height.setValue(15)
        self.spin_height.setSuffix(" mm")
        form.addRow("<b>スライス高さ (積層ピッチ):</b>", self.spin_height)

        # 次の段へ上がる助走距離 (Zランプ)
        self.spin_ramp = QtWidgets.QSpinBox()
        self.spin_ramp.setRange(0, 10000)
        self.spin_ramp.setValue(200)
        self.spin_ramp.setSuffix(" mm")
        form.addRow("<b>次の段へ上がる助走距離:</b>", self.spin_ramp)

        # インターバル距離
        self.spin_interval = QtWidgets.QSpinBox()
        self.spin_interval.setRange(0, 10000)
        self.spin_interval.setValue(100)
        self.spin_interval.setSuffix(" mm")
        form.addRow("<b>インターバル距離 (登り切り後の平坦):</b>", self.spin_interval)

        main_layout.addLayout(form)

        # 表示・保持オプション
        self.chk_transparent = QtWidgets.QCheckBox("元モデルを半透明にして経路を見やすくする")
        self.chk_transparent.setChecked(True)
        self.chk_transparent.toggled.connect(self._apply_target_transparency)
        main_layout.addWidget(self.chk_transparent)

        self.chk_keep_path = QtWidgets.QCheckBox("閉じた後もスライス経路をCAD上に残す")
        self.chk_keep_path.setChecked(True)
        main_layout.addWidget(self.chk_keep_path)

        # 段が上がる箇所の寸法線と吹き出し（画面表示だけ。ファイルやGコードには入らない）
        dim_row = QtWidgets.QHBoxLayout()
        self.chk_dims = QtWidgets.QCheckBox(
            "Show dimensions where the path rises" if is_en
            else "段が上がる箇所に寸法線を表示する"
        )
        self.chk_dims.setChecked(True)
        self.spin_dim_layer = QtWidgets.QSpinBox()
        self.spin_dim_layer.setRange(1, 1)
        self.spin_dim_layer.setValue(1)
        self.spin_dim_layer.setPrefix("Layer " if is_en else "")
        self.spin_dim_layer.setSuffix("" if is_en else " 段目")
        self.spin_dim_layer.setToolTip(
            "Layer whose rise to the next layer is dimensioned" if is_en
            else "この段から次の段へ上がる箇所の寸法を表示します"
        )
        self.chk_dims.toggled.connect(self.on_dimension_option_changed)
        self.spin_dim_layer.valueChanged.connect(self.on_dimension_option_changed)
        dim_row.addWidget(self.chk_dims, 1)
        dim_row.addWidget(self.spin_dim_layer)
        main_layout.addLayout(dim_row)

        msg = (
            "<p style='color:green; margin-top:4px; margin-bottom:4px;'>"
            "※このウィンドウを開いたまま3D画面を回転・拡大して確認できます。<br>"
            "※終点の手前で登り切り、平坦な状態で角を曲がる一筆書き経路を生成します。</p>"
        )
        lbl_guide = QtWidgets.QLabel(msg)
        lbl_guide.setWordWrap(True)
        main_layout.addWidget(lbl_guide)

        self.lbl_status = QtWidgets.QLabel("")
        self.lbl_status.setStyleSheet("color: #0055aa; font-weight: bold;")
        main_layout.addWidget(self.lbl_status)

        main_layout.addWidget(QtWidgets.QLabel("<hr>"))

        # アクションボタン1段目: 3Dスライス生成 / 経路クリア
        preview_row = QtWidgets.QHBoxLayout()
        self.btn_preview = QtWidgets.QPushButton("積層経路を3D生成・更新")
        self.btn_preview.setStyleSheet(
            "background-color: #e1f5fe; font-weight: bold; padding: 7px;"
        )
        self.btn_preview.clicked.connect(self.on_preview_clicked)

        self.btn_clear = QtWidgets.QPushButton("経路を消去")
        self.btn_clear.setStyleSheet("padding: 7px;")
        self.btn_clear.clicked.connect(self.on_clear_clicked)

        preview_row.addWidget(self.btn_preview, 3)
        preview_row.addWidget(self.btn_clear, 1)
        main_layout.addLayout(preview_row)

        # アクションボタン2段目: Gコード保存 / 閉じる
        bottom_row = QtWidgets.QHBoxLayout()
        self.btn_save = QtWidgets.QPushButton("Gコードを生成・保存")
        self.btn_save.setStyleSheet(
            "background-color: #007ACC; color: white; font-weight: bold; padding: 8px;"
        )
        self.btn_save.clicked.connect(self.on_save_clicked)

        self.btn_close = QtWidgets.QPushButton("閉じる")
        self.btn_close.setStyleSheet("padding: 8px;")
        self.btn_close.clicked.connect(self.close)

        bottom_row.addWidget(self.btn_save, 2)
        bottom_row.addWidget(self.btn_close, 1)
        main_layout.addLayout(bottom_row)

    def get_values(self):
        return {
            "data_mode": self.combo_mode.currentIndex(),
            "inward_offset": (self.combo_offset.currentIndex() == 1),
            "slice_width": self.spin_width.value(),
            "slice_height": self.spin_height.value(),
            "ramp_dist": self.spin_ramp.value(),
            "interval_dist": self.spin_interval.value(),
            "make_transparent": self.chk_transparent.isChecked(),
            "keep_path": self.chk_keep_path.isChecked(),
        }

    def on_dimension_option_changed(self, *_args):
        self.spin_dim_layer.setEnabled(self.chk_dims.isChecked())
        self._refresh_dimensions()

    def _refresh_dimensions(self):
        """計算済みの経路から寸法線を描き直す（経路は計算し直さない）"""
        doc, _ = self._get_target_obj()
        if doc is None:
            return
        layers = self.tool.get_rise_layers(doc)
        if layers and self.spin_dim_layer.maximum() != layers[-1]:
            blocked = self.spin_dim_layer.blockSignals(True)
            self.spin_dim_layer.setRange(1, layers[-1])
            self.spin_dim_layer.blockSignals(blocked)
        self.tool.show_dimensions(
            doc, self.spin_dim_layer.value(), self.chk_dims.isChecked()
        )

    def on_reselect_target(self):
        lang = get_language()
        sel = FreeCADGui.Selection.getSelection()
        valid = [
            o for o in sel
            if o.Name != "Slice_Path_Preview" and not o.Name.startswith("Slice_Path_")
        ]
        if not valid:
            msg = (
                "Please select a target 3D model in the tree or 3D view."
                if lang == "English"
                else "ツリーまたは3D画面でスライス対象のモデルを選択してください。"
            )
            QtWidgets.QMessageBox.information(self, translate_text("通知", lang), msg)
            return

        new_obj = valid[0]
        is_mesh = hasattr(new_obj, "Mesh") and new_obj.Mesh is not None
        is_shape = (
            hasattr(new_obj, "Shape")
            and new_obj.Shape is not None
            and not new_obj.Shape.isNull()
        )
        if not is_mesh and not is_shape:
            QtWidgets.QMessageBox.warning(
                self,
                translate_text("データ形式エラー", lang),
                translate_text("スライス可能な3Dデータ（ソリッドまたはメッシュ）を選択してください。", lang)
            )
            return

        self._restore_target_transparency()
        self.doc_name = new_obj.Document.Name
        self.target_name = new_obj.Name
        self._orig_transparency = None
        self._record_initial_transparency()
        self.lbl_target.setText(f"<b>{new_obj.Label}</b>")
        if is_mesh and not is_shape:
            self.combo_mode.setCurrentIndex(1)
        else:
            self.combo_mode.setCurrentIndex(0)
        self.lbl_status.setText("")

    def on_preview_clicked(self):
        lang = get_language()
        doc, target_obj = self._get_target_obj()
        if doc is None or target_obj is None:
            QtWidgets.QMessageBox.warning(
                self,
                translate_text("エラー", lang),
                translate_text("対象モデルが見つかりません。「選択切替」から選び直してください。", lang)
            )
            return

        vals = self.get_values()
        res = self.tool.build_and_show_slice_path(doc, target_obj, vals, parent_widget=self)
        if res is not None:
            _, layers_count, pts_count = res
            self._refresh_dimensions()
            self._apply_target_transparency(vals["make_transparent"])
            if lang == "English":
                self.lbl_status.setText(
                    f"Sliced: {layers_count} layers / {pts_count:,} pts (Saved in tree)"
                )
            else:
                self.lbl_status.setText(
                    f"スライス完了: 全 {layers_count} 層 / {pts_count:,} 点 (ツリーに出力済み)"
                )

    def on_clear_clicked(self):
        lang = get_language()
        doc, _ = self._get_target_obj()
        if doc is not None:
            self.tool.remove_preview_object(doc)
        self._restore_target_transparency()
        self.lbl_status.setText(
            "Cleared slice path." if lang == "English" else "スライス経路を消去しました。"
        )

    def on_save_clicked(self):
        lang = get_language()
        doc, target_obj = self._get_target_obj()
        if doc is None or target_obj is None:
            QtWidgets.QMessageBox.warning(
                self,
                translate_text("エラー", lang),
                translate_text("対象モデルが見つかりません。「選択切替」から選び直してください。", lang)
            )
            return

        vals = self.get_values()
        saved, layers_count, pts_count = self.tool.export_gcode_from_dialog(
            doc, target_obj, vals, parent_widget=self
        )
        if saved:
            if vals["keep_path"]:
                self._refresh_dimensions()
                self._apply_target_transparency(vals["make_transparent"])
                if lang == "English":
                    self.lbl_status.setText(
                        f"G-Code Saved! ({layers_count} layers / {pts_count:,} pts kept in CAD)"
                    )
                else:
                    self.lbl_status.setText(
                        f"Gコード保存完了！ (全 {layers_count} 層 / スライス経路をCADに保持中)"
                    )
            else:
                self.tool.remove_preview_object(doc)
                self._restore_target_transparency()

    def closeEvent(self, event):
        global _slice_dialog_window
        doc, _ = self._get_target_obj()
        # 「閉じた後もスライス経路をCAD上に残す」がOFFのときだけ削除する（デフォルトはONで保持）
        if not self.chk_keep_path.isChecked():
            if doc is not None:
                self.tool.remove_preview_object(doc)
            self._restore_target_transparency()

        if _slice_dialog_window is self:
            _slice_dialog_window = None
        super(SliceGCodeDialog, self).closeEvent(event)


class Tool_MakeSliceGCode:
    def GetResources(self):
        icon_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "icons", "slice.png"
        ).replace('\\', '/')
        return {
            'Pixmap': icon_path,
            'MenuText': "Gコードスライサー",
            'ToolTip': "選択したモデルから建設3Dプリンター用の連続スパイラル経路とGコードを作成します"
        }

    def get_rise_layers(self, doc):
        """段が上がる箇所を計算済みの段番号の一覧（doc の経路でなければ空）"""
        if doc is None or getattr(self, "_rise_doc", None) != doc.Name:
            return []
        return [r["layer"] for r in getattr(self, "_rises", [])]

    def clear_dimensions(self, doc):
        """経路オブジェクトに付けた寸法線の表示を取り除く"""
        obj = doc.getObject("Slice_Path_Preview") if doc is not None else None
        if obj is None or getattr(obj, "ViewObject", None) is None:
            return
        try:
            root = obj.ViewObject.RootNode
            for i in range(root.getNumChildren() - 1, -1, -1):
                name = root.getChild(i).getName()
                name = name.getString() if hasattr(name, "getString") else str(name)
                if name == DIM_NODE_NAME:
                    root.removeChild(i)
        except Exception as e:
            FreeCAD.Console.PrintWarning(f"Slice dimensions: {e}\n")

    def show_dimensions(self, doc, layer, visible=True):
        """段が上がる区間の色分けと、選んだ段の寸法線・吹き出しを3D画面に描く

        3D画面の表示部品だけを使うので、モデル・保存ファイル・Gコードは変わらない。
        """
        self.clear_dimensions(doc)
        if not visible or not self.get_rise_layers(doc):
            return False
        obj = doc.getObject("Slice_Path_Preview")
        if obj is None or getattr(obj, "ViewObject", None) is None:
            return False

        try:
            from pivy import coin

            rise = next((r for r in self._rises if r["layer"] == layer), None)
            if rise is None:
                rise = min(self._rises, key=lambda r: abs(r["layer"] - layer))
            lines, labels = build_rise_annotation(
                rise, self._rise_model_size, get_language() == "English"
            )

            # 壁の裏側に隠れないよう、いつも手前に描く
            group = coin.SoAnnotation()
            pick = coin.SoPickStyle()
            pick.style.setValue(coin.SoPickStyle.UNPICKABLE)
            light = coin.SoLightModel()
            light.model.setValue(coin.SoLightModel.BASE_COLOR)
            group.addChild(pick)
            group.addChild(light)
            ramps = [r["ramp_pts"] for r in self._rises if len(r["ramp_pts"]) >= 2]
            if ramps:
                group.addChild(_make_line_node(coin, ramps, RISE_COLOR, 5.0))
            group.addChild(_make_line_node(coin, lines, DIM_COLOR, 2.0))
            for pos, rows in labels:
                group.addChild(_make_label_node(coin, pos, rows, DIM_COLOR))

            # ツリーで経路を非表示にしたら、寸法線も一緒に消えるようにする
            switch = coin.SoSwitch()
            switch.setName(DIM_NODE_NAME)
            for _ in range(16):
                switch.addChild(group)
            try:
                switch.whichChild.connectFrom(obj.ViewObject.SwitchNode.whichChild)
            except Exception:
                switch.whichChild.setValue(0)
            obj.ViewObject.RootNode.addChild(switch)
            FreeCADGui.updateGui()
            return True
        except Exception as e:
            FreeCAD.Console.PrintWarning(f"Slice dimensions: {e}\n")
            return False

    def remove_preview_object(self, doc=None):
        doc = doc or FreeCAD.activeDocument()
        if doc is not None:
            if getattr(self, "_rise_doc", None) == doc.Name:
                self._rises = []
                self._rise_doc = None
            old_preview = doc.getObject("Slice_Path_Preview")
            if old_preview is not None:
                try:
                    doc.openTransaction("Clear Slice Path")
                    doc.removeObject(old_preview.Name)
                    doc.commitTransaction()
                    doc.recompute()
                except Exception:
                    try:
                        doc.abortTransaction()
                    except Exception:
                        pass

    def get_working_shape(self, target_obj, mode_idx):
        """選択されたモードとオブジェクトからスライス用のShapeを生成する"""
        if mode_idx == 1 and hasattr(target_obj, "Mesh") and target_obj.Mesh is not None:
            import MeshPart
            return MeshPart.meshToShape(target_obj.Mesh)

        if hasattr(target_obj, "Shape") and target_obj.Shape is not None and not target_obj.Shape.isNull():
            return target_obj.Shape

        if hasattr(target_obj, "Mesh") and target_obj.Mesh is not None:
            import MeshPart
            return MeshPart.meshToShape(target_obj.Mesh)

        return None

    def _discretize_wire_clean(self, wire, layer_h):
        """直線エッジの角頂点を厳密に維持しつつ、曲線エッジのみ適切な密度で離散化する"""
        edges = list(getattr(wire, "OrderedEdges", wire.Edges))
        if not edges:
            return []

        defl = max(0.2, min(2.0, float(layer_h) * 0.1))

        def _edge_points(e):
            try:
                if isinstance(e.Curve, (Part.Line, Part.LineSegment)):
                    return [e.Vertexes[0].Point, e.Vertexes[-1].Point]
            except Exception:
                pass
            try:
                pts_e = list(e.discretize(Deflection=defl))
                if len(pts_e) < 4 and e.isClosed():
                    pts_e = list(e.discretize(Number=64))
                return pts_e
            except Exception:
                return [v.Point for v in e.Vertexes]

        if len(edges) == 1:
            pts = _edge_points(edges[0])
        else:
            pts = _edge_points(edges[0])
            e1_pts = _edge_points(edges[1])
            if pts and e1_pts:
                d_end = min((pts[-1] - e1_pts[0]).Length, (pts[-1] - e1_pts[-1]).Length)
                d_start = min((pts[0] - e1_pts[0]).Length, (pts[0] - e1_pts[-1]).Length)
                if d_start < d_end:
                    pts.reverse()

            for e in edges[1:]:
                e_pts = _edge_points(e)
                if not e_pts:
                    continue
                if not pts:
                    pts.extend(e_pts)
                    continue
                if (e_pts[-1] - pts[-1]).Length < (e_pts[0] - pts[-1]).Length:
                    e_pts.reverse()
                if (e_pts[0] - pts[-1]).Length < 1e-3:
                    pts.extend(e_pts[1:])
                else:
                    pts.extend(e_pts)

        # 重複連続点の除去
        clean = []
        for p in pts:
            if not clean or (p - clean[-1]).Length > 1e-4:
                clean.append(p)

        if len(clean) < 2:
            return []

        if wire.isClosed():
            if (clean[0] - clean[-1]).Length > 1e-4:
                clean.append(clean[0])
            elif len(clean) >= 3:
                clean[-1] = clean[0]

            # 閉ループの周回向きを全層で反時計回り(CCW)に統一（層継ぎ目での急反転防止）
            if len(clean) >= 4:
                signed_area2 = sum(
                    clean[i].x * clean[i + 1].y - clean[i + 1].x * clean[i].y
                    for i in range(len(clean) - 1)
                )
                if signed_area2 < 0.0:
                    clean.reverse()

        return clean

    def _align_closed_loop_seam(self, points, prev_pt):
        """前層の終点 prev_pt に最も近い外周上の点から次層を開始させ、継ぎ目ジャンプを防ぐ"""
        ring = points[:-1]
        n_ring = len(ring)
        if n_ring < 3:
            return points

        best_d2 = float("inf")
        best_i = 0
        best_t = 0.0
        best_q = ring[0]

        for i in range(n_ring):
            p1 = ring[i]
            p2 = ring[(i + 1) % n_ring]
            dx = p2.x - p1.x
            dy = p2.y - p1.y
            len2 = dx * dx + dy * dy
            if len2 < 1e-12:
                t = 0.0
            else:
                t = ((prev_pt.x - p1.x) * dx + (prev_pt.y - p1.y) * dy) / len2
                t = max(0.0, min(1.0, t))

            qx = p1.x + dx * t
            qy = p1.y + dy * t
            qz = p1.z + (p2.z - p1.z) * t
            d2 = (qx - prev_pt.x) ** 2 + (qy - prev_pt.y) ** 2
            if d2 < best_d2:
                best_d2 = d2
                best_i = i
                best_t = t
                best_q = FreeCAD.Vector(qx, qy, qz)

        if best_t <= 1e-4:
            idx = best_i
            return ring[idx:] + ring[:idx] + [ring[idx]]
        elif best_t >= 1.0 - 1e-4:
            idx = (best_i + 1) % n_ring
            return ring[idx:] + ring[:idx] + [ring[idx]]
        else:
            next_idx = (best_i + 1) % n_ring
            ordered_ring = ring[next_idx:] + ring[:next_idx]
            return [best_q] + ordered_ring + [best_q]

    def generate_spiral_path(
        self, shape, layer_h, ramp_dist, interval_dist,
        slice_width=0.0, inward_offset=False, progress_cb=None, lang="日本語"
    ):
        """モデルを水平切断し、Z軸を補間しながら一番上まで1本の連続した線を計算する"""
        self._new_rises = []  # 段が上がる箇所の記録（寸法線の表示用）
        self._missing, self._extra, self._not_offset = [], [], []   # 知らせることのある層の番号
        if not shape or shape.isNull():
            return [], 0

        bbox = shape.BoundBox
        z_min = bbox.ZMin
        z_max = bbox.ZMax
        total_height = z_max - z_min

        # 0.01mm 以下の端数（STLなどの丸め誤差）では層を増やさない
        layers_count = int(math.ceil((total_height - 0.01) / float(layer_h)))
        spiral_points = []

        if layers_count <= 0:
            return spiral_points, 0

        p_len = (bbox.XMax - bbox.XMin) + 5000.0
        p_wid = (bbox.YMax - bbox.YMin) + 5000.0
        normal_dir = FreeCAD.Vector(0, 0, 1)

        prev_pt = None

        try:
            import DraftGeomUtils
            has_draft = True
        except ImportError:
            has_draft = False

        for layer_idx in range(layers_count):
            if progress_cb and (layer_idx % max(1, layers_count // 15) == 0):
                pct = 10 + int(60 * (layer_idx / float(layers_count)))
                msg = (
                    f"Slicing layer ({layer_idx + 1}/{layers_count})..."
                    if lang == "English"
                    else f"断面スライスを計算中 ({layer_idx + 1}/{layers_count} 層)..."
                )
                progress_cb(pct, msg)

            if layer_idx == layers_count - 1:
                current_z = max(z_min + 0.05, z_max - 0.5)
            else:
                current_z = z_min + (layer_idx * layer_h) + (layer_h / 2.0)
                if current_z >= z_max:
                    current_z = max(z_min + 0.05, z_max - 0.5)

            try:
                # 高速な shape.slice を優先し、開サーフェス等で空の場合は section へフォールバック
                wires = []
                try:
                    wires = list(shape.slice(normal_dir, current_z))
                except Exception:
                    wires = []

                if not wires:
                    pnt = FreeCAD.Vector(bbox.XMin - 2500.0, bbox.YMin - 2500.0, current_z)
                    cross_plane = Part.makePlane(p_len, p_wid, pnt, normal_dir)
                    slice_intersection = shape.section(cross_plane)
                    if slice_intersection and slice_intersection.Edges:
                        if has_draft:
                            try:
                                wires = DraftGeomUtils.findWires(slice_intersection.Edges)
                            except Exception:
                                wires = []
                        if not wires:
                            try:
                                wires = [Part.Wire(Part.__sortEdges__(slice_intersection.Edges))]
                            except Exception:
                                pass

                if not wires:
                    self._missing.append(layer_idx + 1)
                    continue

                wires.sort(key=lambda w: w.Length, reverse=True)
                target_wire = wires[0]
                if len(wires) > 1:
                    self._extra.append(layer_idx + 1)

                # ユーザーが「ノズル中心オフセット」を選択した場合のみ内側へ1/2幅オフセット
                if inward_offset and slice_width > 0.1 and target_wire.isClosed():
                    inward_r = slice_width / 2.0
                    before = target_wire
                    w_bb = target_wire.BoundBox
                    if min(w_bb.XLength, w_bb.YLength) > (slice_width * 1.3):
                        try:
                            off_shape = Part.Face(target_wire).makeOffset2D(-inward_r)
                            if off_shape and not off_shape.isNull() and off_shape.Wires:
                                off_wires = sorted(
                                    off_shape.Wires, key=lambda w: w.Length, reverse=True
                                )
                                if off_wires[0].Length > slice_width:
                                    target_wire = off_wires[0]
                        except Exception:
                            pass
                    if target_wire is before:       # 内側へ寄せられず、外側の線のまま通る
                        self._not_offset.append(layer_idx + 1)

                is_closed_wire = bool(target_wire.isClosed())
                points = self._discretize_wire_clean(target_wire, layer_h)
                if not points or len(points) < 2:
                    self._missing.append(layer_idx + 1)
                    continue

                if prev_pt is not None and is_closed_wire and len(points) >= 4:
                    points = self._align_closed_loop_seam(points, prev_pt)

                total_length = sum(
                    (points[i] - points[i - 1]).Length for i in range(1, len(points))
                )

                # ノズル先端は各層の上面を通る（1層目 = 底面 + 積層ピッチ、上限はモデル上面）
                base_z = min(z_max, z_min + ((layer_idx + 1) * layer_h))
                next_z = min(z_max, base_z + layer_h)

                eff_ramp = float(ramp_dist)
                eff_interval = float(interval_dist)
                if total_length > 0.0 and (eff_ramp + eff_interval) > total_length:
                    ratio_scale = total_length / (eff_ramp + eff_interval)
                    eff_ramp *= ratio_scale
                    eff_interval *= ratio_scale

                flat_length = max(0.0, total_length - eff_ramp - eff_interval)
                ramp_end_length = max(flat_length, total_length - eff_interval)

                final_points = [(points[0], 0.0)]
                current_len = 0.0

                for i in range(1, len(points)):
                    p_start = points[i - 1]
                    p_end = points[i]
                    seg_len = (p_end - p_start).Length

                    len_before = current_len
                    len_after = current_len + seg_len

                    if eff_ramp > 0.001 and seg_len > 1e-6:
                        if len_before < flat_length < len_after:
                            r1 = (flat_length - len_before) / seg_len
                            final_points.append((p_start + (p_end - p_start) * r1, flat_length))
                        if len_before < ramp_end_length < len_after:
                            r2 = (ramp_end_length - len_before) / seg_len
                            final_points.append((p_start + (p_end - p_start) * r2, ramp_end_length))

                    final_points.append((p_end, len_after))
                    current_len = len_after

                ramp_span = ramp_end_length - flat_length

                for pt, c_len in final_points:
                    if total_length > 0.0 and layer_idx < layers_count - 1:
                        if eff_ramp <= 0.001 or ramp_span <= 1e-6:
                            interp_z = next_z if c_len >= (total_length - 0.001) else base_z
                        elif c_len <= flat_length:
                            interp_z = base_z
                        elif c_len <= ramp_end_length:
                            interp_z = (
                                base_z + ((c_len - flat_length) / ramp_span) * (next_z - base_z)
                            )
                        else:
                            interp_z = next_z
                    else:
                        interp_z = base_z

                    interp_z = min(interp_z, z_max)
                    new_pt = FreeCAD.Vector(pt.x, pt.y, interp_z)

                    if len(spiral_points) == 0 or (new_pt - spiral_points[-1]).Length > 0.01:
                        spiral_points.append(new_pt)

                    prev_pt = new_pt

                if total_length > 0.0 and layer_idx < layers_count - 1 and next_z - base_z > 1e-6:
                    self._new_rises.append(self._make_rise_record(
                        layer_idx + 1, final_points, base_z, next_z, flat_length, ramp_end_length,
                        eff_ramp > 0.001 and ramp_span > 1e-6, float(ramp_dist), float(interval_dist)
                    ))

            except Exception as e:
                self._missing.append(layer_idx + 1)
                FreeCAD.Console.PrintError(f"Layer {layer_idx + 1} section error: {str(e)}\n")

        return spiral_points, layers_count

    def slice_notes(self, lang):
        """経路について知らせる文の一覧"""
        en, out = lang == "English", []
        if self._missing:
            out.append(f"{len(self._missing)} layer(s) could not be sliced and are missing from the path: {_layer_list(self._missing)}" if en
                       else f"断面を作れず、経路が抜けている層が {len(self._missing)} 層あります: {_layer_list(self._missing)}")
        if self._extra:
            out.append(f"{len(self._extra)} layer(s) have more than one outline. Only the longest one is in the path: {_layer_list(self._extra)}" if en
                       else f"輪郭が2つ以上ある層が {len(self._extra)} 層あります。経路にしたのは、一番長い輪郭だけです: {_layer_list(self._extra)}")
        if self._not_offset:
            out.append(f"{len(self._not_offset)} layer(s) could not be offset inward; the nozzle follows the outer surface: {_layer_list(self._not_offset)}" if en
                       else f"内側へ寄せられず、外側の面を通る層が {len(self._not_offset)} 層あります: {_layer_list(self._not_offset)}")
        return out

    @staticmethod
    def _make_rise_record(layer, final_points, base_z, next_z, rise_start, rise_end,
                          has_ramp, ramp_set, flat_set):
        """1つの段の「上がる区間」と「登り切った後の平坦な区間」を取り出す"""
        eps = 1e-6
        ramp_pts, flat_pts = [], []
        span = max(rise_end - rise_start, eps)
        if has_ramp:
            for pt, c_len in final_points:
                if rise_start - eps <= c_len <= rise_end + eps:
                    ratio = min(1.0, max(0.0, (c_len - rise_start) / span))
                    ramp_pts.append(FreeCAD.Vector(pt.x, pt.y, base_z + ratio * (next_z - base_z)))
                if c_len >= rise_end - eps:
                    flat_pts.append(FreeCAD.Vector(pt.x, pt.y, next_z))
        last_pt, total = final_points[-1]
        if total - rise_end < 0.05:
            flat_pts = []
        return {
            "layer": layer, "base_z": base_z, "next_z": next_z,
            "ramp_pts": ramp_pts, "flat_pts": flat_pts,
            "ramp_len": rise_end - rise_start if has_ramp else 0.0,
            "flat_len": total - rise_end if has_ramp else 0.0,
            "ramp_set": ramp_set, "flat_set": flat_set,
            "end": FreeCAD.Vector(last_pt.x, last_pt.y, next_z),
            "last_seg": [p for p, _ in final_points[-2:]],
        }

    def _upsert_slice_object(self, doc, spiral_points):
        """Slice_Path_Preview オブジェクトを消さずに作成・更新し、視認性を最大化する"""
        polygon_shape = Part.makePolygon(spiral_points)

        preview_obj = doc.getObject("Slice_Path_Preview")
        if preview_obj is None:
            preview_obj = doc.addObject("Part::Feature", "Slice_Path_Preview")

        preview_obj.Shape = polygon_shape
        self._rises = list(getattr(self, "_new_rises", []))
        self._rise_doc = doc.Name
        self._rise_model_size = max(polygon_shape.BoundBox.DiagonalLength, 1.0)
        if hasattr(preview_obj, "ViewObject") and preview_obj.ViewObject is not None:
            preview_obj.ViewObject.Visibility = True
            preview_obj.ViewObject.LineColor = (0.0, 0.45, 1.0)
            preview_obj.ViewObject.PointColor = (0.0, 0.45, 1.0)
            preview_obj.ViewObject.LineWidth = 3.0

        # 元モデルの黄色い選択ハイライトが線を覆い隠さないよう選択解除
        try:
            FreeCADGui.Selection.clearSelection()
        except Exception:
            pass

        return preview_obj

    def build_and_show_slice_path(self, doc, target_obj, vals, parent_widget=None):
        """スパイラル経路を計算して3D画面とツリーに出力する"""
        lang = get_language()

        doc.openTransaction("Generate Slice Path")
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("スパイラル・プレビュー生成", lang),
                    initial_text=translate_text("1本の連続経路を計算中...", lang)
                )

                working_shape = self.get_working_shape(target_obj, vals["data_mode"])
                if not working_shape:
                    doc.abortTransaction()
                    QtWidgets.QMessageBox.warning(
                        parent_widget,
                        translate_text("警告", lang),
                        translate_text("形状データの抽出に失敗しました。", lang)
                    )
                    return None

                spiral_points, layers_count = self.generate_spiral_path(
                    working_shape,
                    vals["slice_height"],
                    vals["ramp_dist"],
                    vals["interval_dist"],
                    slice_width=vals["slice_width"],
                    inward_offset=vals["inward_offset"],
                    progress_cb=bar.update,
                    lang=lang
                )

                if len(spiral_points) < 2:
                    doc.abortTransaction()
                    QtWidgets.QMessageBox.warning(
                        parent_widget,
                        translate_text("警告", lang),
                        translate_text("経路が抽出できませんでした。\nモデルの形状を確認してください。", lang)
                    )
                    return None

                bar.update(85, translate_text("3Dスライス経路オブジェクトを構築中...", lang))
                self._upsert_slice_object(doc, spiral_points)

                doc.commitTransaction()
                doc.recompute()
                bar.update(100, translate_text("プレビューを表示しました！", lang))

            FreeCADGui.updateGui()
            notes = self.slice_notes(lang)
            if notes:
                QtWidgets.QMessageBox.warning(parent_widget, translate_text("警告", lang), "\n\n".join(notes))
            return spiral_points, layers_count, len(spiral_points)

        except Exception as e:
            try:
                doc.abortTransaction()
            except Exception:
                pass
            FreeCAD.Console.PrintError(f"Slicing failed: {str(e)}\n")
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"An error occurred during slice generation:\n{str(e)}"
                if lang == "English"
                else f"スライス経路の生成中にエラーが発生しました:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(parent_widget, err_title, err_msg)
            return None

    def export_gcode_from_dialog(self, doc, target_obj, vals, parent_widget=None):
        """スライス経路の3Dオブジェクトを更新・保持したままGコードファイルを書き出す"""
        lang = get_language()
        slice_w = vals["slice_width"]
        layer_h = vals["slice_height"]
        ramp_dist = vals["ramp_dist"]
        interval_dist = vals["interval_dist"]

        file_filters = "Tam Printer Files (*.mod);;G-Code Files (*.gcode *.nc);;All Files (*)"
        save_title = "Save G-Code" if lang == "English" else "Gコード保存"
        default_name = f"{target_obj.Name}_Spiral.gcode"
        file_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            parent_widget, save_title, default_name, file_filters
        )
        if not file_path:
            # ファイル保存をキャンセルしても既存の3Dスライス経路は消さずにそのまま残す
            return False, 0, 0

        doc.openTransaction("Generate Slice GCode")
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("Gコード生成工場", lang),
                    initial_text=translate_text("一筆書きの軌跡を計算中...", lang)
                )

                working_shape = self.get_working_shape(target_obj, vals["data_mode"])
                if not working_shape:
                    raise ValueError(translate_text("有効な形状データを取得できませんでした。", lang))

                spiral_points, layers_count = self.generate_spiral_path(
                    working_shape,
                    layer_h,
                    ramp_dist,
                    interval_dist,
                    slice_width=slice_w,
                    inward_offset=vals["inward_offset"],
                    progress_cb=bar.update,
                    lang=lang
                )

                if len(spiral_points) < 2:
                    doc.abortTransaction()
                    QtWidgets.QMessageBox.warning(
                        parent_widget,
                        translate_text("エラー", lang),
                        translate_text("経路が空のため、Gコードを生成できません。", lang)
                    )
                    return False, 0, 0

                notes = self.slice_notes(lang)
                if self._missing:                   # 抜けた層は、造形すると崩れるので、書き出す前に確かめる
                    ask = "Export the G-code anyway?" if lang == "English" else "このままGコードを書き出しますか？"
                    if QtWidgets.QMessageBox.question(
                            parent_widget, translate_text("警告", lang), "\n\n".join(notes + [ask]),
                            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                            QtWidgets.QMessageBox.No) != QtWidgets.QMessageBox.Yes:
                        doc.abortTransaction()
                        return False, 0, 0

                if vals["keep_path"]:
                    bar.update(82, translate_text("3Dスライス経路をCADツリーへ保存中...", lang))
                    self._upsert_slice_object(doc, spiral_points)

                bar.update(90, translate_text("Gコードファイルを書き出し中...", lang))
                offset_desc = "Inward 1/2 Width" if vals["inward_offset"] else "Outer Surface"
                gcode_lines = [
                    "; Generated by Click Factory Construction Slicer",
                    f"; Layer Height: {layer_h} mm, Nozzle/Slice Width: {slice_w} mm",
                    f"; Ramp Dist: {ramp_dist} mm, Interval Dist: {interval_dist} mm",
                    f"; Data Mode: {'Surface/Mesh' if vals['data_mode'] == 1 else 'Solid'} ({offset_desc})",
                    "; Path Type: Continuous Spiral",
                    "G90 ; Absolute positioning",
                    "G21 ; Unit to mm",
                    "M302 ; Allow cold extrusion",
                    "G0 F3000\nG1 F1200\nG0 Z50.0",
                ]

                p0 = spiral_points[0]
                gcode_lines.append("\n; --- START POINT ---")
                gcode_lines.append(f"G0 X{p0.x:.2f} Y{p0.y:.2f} Z{p0.z:.2f}")

                gcode_lines.append("\n; --- CONTINUOUS SPIRAL PATH ---")
                for pt in spiral_points[1:]:
                    gcode_lines.append(f"G1 X{pt.x:.2f} Y{pt.y:.2f} Z{pt.z:.2f}")

                last_pt = spiral_points[-1]
                gcode_lines.append("\n; --- END RETRACT ---")
                gcode_lines.append(f"G0 Z{last_pt.z + 20.0:.2f} ; Safe retract")
                gcode_lines.append("\n; --- END OF GCODE ---\nM30")

                with open(file_path, "w", encoding="utf-8") as f:
                    f.write("\n".join(gcode_lines))

                doc.commitTransaction()
                doc.recompute()
                bar.update(100, translate_text("完了！", lang))

            done_title = "Completed" if lang == "English" else "完了"
            done_msg = (
                f"G-code file saved successfully:\n{file_path}"
                if lang == "English"
                else f"Gコードデータを保存しました:\n{file_path}"
            )
            if notes:
                done_msg += "\n\n" + "\n\n".join(notes)
            QtWidgets.QMessageBox.information(parent_widget, done_title, done_msg)
            return True, layers_count, len(spiral_points)

        except Exception as e:
            try:
                doc.abortTransaction()
            except Exception:
                pass
            err_title = "Error" if lang == "English" else "エラー"
            err_msg = (
                f"Failed to generate G-code:\n{str(e)}"
                if lang == "English"
                else f"データ生成に失敗:\n{str(e)}"
            )
            QtWidgets.QMessageBox.critical(parent_widget, err_title, err_msg)
            return False, 0, 0

    def Activated(self):
        global _slice_dialog_window
        lang = get_language()

        # 既に開いているスライサー窓があれば先に閉じる
        if _slice_dialog_window is not None:
            try:
                _slice_dialog_window.close()
            except RuntimeError:
                pass
            except Exception:
                pass
            _slice_dialog_window = None

        selection = FreeCADGui.Selection.getSelection()
        valid_sel = [
            o for o in selection
            if o.Name != "Slice_Path_Preview" and not o.Name.startswith("Slice_Path_")
        ]

        if not valid_sel:
            QtWidgets.QMessageBox.warning(
                None,
                translate_text("エラー", lang),
                translate_text("スライスする立体モデルを1つ選択してから実行してください。", lang)
            )
            return

        target_obj = valid_sel[0]
        is_mesh = hasattr(target_obj, "Mesh") and target_obj.Mesh is not None
        is_shape = (
            hasattr(target_obj, "Shape")
            and target_obj.Shape is not None
            and not target_obj.Shape.isNull()
        )

        if not is_mesh and not is_shape:
            QtWidgets.QMessageBox.critical(
                None,
                translate_text("データ形式エラー", lang),
                translate_text("スライス可能な3Dデータ（ソリッドまたはメッシュ）を選択してください。", lang)
            )
            return

        _slice_dialog_window = SliceGCodeDialog(
            tool_instance=self,
            doc_name=target_obj.Document.Name,
            target_name=target_obj.Name,
            default_is_mesh=(is_mesh and not is_shape),
            parent=FreeCADGui.getMainWindow()
        )
        _slice_dialog_window.show()


# 新旧どちらの Controller.py からでも呼び出せるよう両方のコマンドIDで登録
_slice_tool_instance = Tool_MakeSliceGCode()
FreeCADGui.addCommand('Construction_MakeSliceGCode', _slice_tool_instance)
FreeCADGui.addCommand('Ring_MakeSliceGCode', _slice_tool_instance)
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/TextStamp/MakeQRCode.py
"""文字・URL・Wi-Fi の設定から QRコードを作り、立体のプレートにする

QRコードの計算は、このファイルの中だけで行う（インターネットには接続しない）。
QRコードは株式会社デンソーウェーブの登録商標です。
"""
import os

import FreeCAD
import FreeCADGui
import Part

import Core.Progress as Progress
from Core.Controller import TranslatedDialog, translate_text
from Core.Language import get_language
from Core.Parts import begin_parts, bundle_parts
from Core.QtCompat import QtCore, QtGui, QtWidgets


def _t(ja, en):
    return en if get_language() == "English" else ja


# ================================================================ QRコードの計算
MAX_VERSION = 20      # 97 x 97 マスまで（これより細かいと3Dプリントに向かない）
QUIET = 4             # 周りに必要な余白（マス）

_ECC_FORMAT = {"L": 1, "M": 0, "Q": 3, "H": 2}
_ECC_LEN = {          # 1ブロックあたりの予備データの数（バージョン1〜20）
    "L": [7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22, 24, 28, 30, 28, 28],
    "M": [10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26],
    "Q": [13, 22, 18, 26, 18, 24, 18, 22, 20, 24, 28, 26, 24, 20, 30, 24, 28, 28, 26, 30],
    "H": [17, 28, 22, 16, 22, 28, 26, 26, 24, 28, 24, 28, 22, 24, 24, 30, 28, 28, 26, 28],
}
_ECC_BLOCKS = {       # ブロックの数
    "L": [1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6, 6, 6, 6, 7, 8],
    "M": [1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16],
    "Q": [1, 1, 2, 2, 4, 4, 6, 6, 8, 8, 8, 10, 12, 16, 12, 17, 16, 18, 21, 20],
    "H": [1, 1, 2, 4, 4, 4, 5, 6, 8, 8, 11, 11, 16, 16, 18, 16, 19, 21, 25, 25],
}
_ALNUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:"


def _raw_modules(ver):
    """目印を除いて、データに使えるマスの数"""
    count = (16 * ver + 128) * ver + 64
    if ver >= 2:
        align = ver // 7 + 2
        count -= (25 * align - 10) * align - 55
        if ver >= 7:
            count -= 36
    return count


def _data_codewords(ver, ecc):
    return _raw_modules(ver) // 8 - _ECC_LEN[ecc][ver - 1] * _ECC_BLOCKS[ecc][ver - 1]


def _gf_mul(a, b):
    result = 0
    for i in range(7, -1, -1):
        result = (result << 1) ^ ((result >> 7) * 0x11D)
        result ^= ((b >> i) & 1) * a
    return result


def _rs_divisor(degree):
    poly = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            poly[j] = _gf_mul(poly[j], root)
            if j + 1 < degree:
                poly[j] ^= poly[j + 1]
        root = _gf_mul(root, 2)
    return poly


def _rs_remainder(data, divisor):
    rem = [0] * len(divisor)
    for value in data:
        factor = value ^ rem.pop(0)
        rem.append(0)
        for i, coef in enumerate(divisor):
            rem[i] ^= _gf_mul(coef, factor)
    return rem


def _encode_bits(text, ver):
    """文字を 0/1 の並びにする。数字だけ・英大文字だけなら短い方式を使う"""
    group = 0 if ver <= 9 else 1
    bits = []

    def _put(value, length):
        bits.extend((value >> i) & 1 for i in range(length - 1, -1, -1))

    if text and all(c in "0123456789" for c in text):
        _put(1, 4)
        _put(len(text), (10, 12)[group])
        for i in range(0, len(text), 3):
            part = text[i:i + 3]
            _put(int(part), len(part) * 3 + 1)
    elif text and all(c in _ALNUM for c in text):
        _put(2, 4)
        _put(len(text), (9, 11)[group])
        for i in range(0, len(text), 2):
            part = [_ALNUM.index(c) for c in text[i:i + 2]]
            if len(part) == 2:
                _put(part[0] * 45 + part[1], 11)
            else:
                _put(part[0], 6)
    else:
        data = text.encode("utf-8")
        _put(4, 4)
        _put(len(data), (8, 16)[group])
        for value in data:
            _put(value, 8)
    return bits


def _add_ecc(data, ver, ecc):
    blocks, ecc_len = _ECC_BLOCKS[ecc][ver - 1], _ECC_LEN[ecc][ver - 1]
    raw = _raw_modules(ver) // 8
    short_count = blocks - raw % blocks
    short_len = raw // blocks
    divisor = _rs_divisor(ecc_len)
    parts, pos = [], 0
    for i in range(blocks):
        size = short_len - ecc_len + (0 if i < short_count else 1)
        body = data[pos:pos + size]
        pos += size
        parts.append((body, _rs_remainder(body, divisor)))
    result = []
    for i in range(short_len - ecc_len + 1):
        result.extend(body[i] for body, _ in parts if i < len(body))
    for i in range(ecc_len):
        result.extend(tail[i] for _, tail in parts)
    return result


def _align_positions(ver):
    if ver == 1:
        return []
    count = ver // 7 + 2
    step = (ver * 8 + count * 3 + 5) // (count * 4 - 4) * 2
    positions = [ver * 4 + 10 - i * step for i in range(count - 1)]
    return [6] + positions[::-1]


_MASKS = (
    lambda x, y: (x + y) % 2 == 0,
    lambda x, y: y % 2 == 0,
    lambda x, y: x % 3 == 0,
    lambda x, y: (x + y) % 3 == 0,
    lambda x, y: (x // 3 + y // 2) % 2 == 0,
    lambda x, y: x * y % 2 + x * y % 3 == 0,
    lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
    lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0,
)


def _draw_function_patterns(ver):
    """目印（位置・位置合わせ・タイミング）を描く。戻り値: (白黒の表, 使用済みの表)"""
    size = ver * 4 + 17
    dark = [[False] * size for _ in range(size)]
    used = [[False] * size for _ in range(size)]

    def _set(x, y, value):
        dark[y][x] = bool(value)
        used[y][x] = True

    for i in range(size):
        _set(6, i, i % 2 == 0)
        _set(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                x, y = cx + dx, cy + dy
                if 0 <= x < size and 0 <= y < size:
                    _set(x, y, max(abs(dx), abs(dy)) not in (2, 4))
    pos = _align_positions(ver)
    last = len(pos) - 1
    for i, cx in enumerate(pos):
        for j, cy in enumerate(pos):
            if (i, j) in ((0, 0), (0, last), (last, 0)):
                continue
            for dy in range(-2, 3):
                for dx in range(-2, 3):
                    _set(cx + dx, cy + dy, max(abs(dx), abs(dy)) != 1)
    if ver >= 7:
        rem = ver
        for _ in range(12):
            rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
        bits = ver << 12 | rem
        for i in range(18):
            a, b = size - 11 + i % 3, i // 3
            _set(a, b, bits >> i & 1)
            _set(b, a, bits >> i & 1)
    return dark, used, _set


def _draw_format(size, setter, ecc, mask):
    data = _ECC_FORMAT[ecc] << 3 | mask
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ ((rem >> 9) * 0x537)
    bits = (data << 10 | rem) ^ 0x5412
    get = [bits >> i & 1 for i in range(15)]
    for i in range(6):
        setter(8, i, get[i])
    setter(8, 7, get[6])
    setter(8, 8, get[7])
    setter(7, 8, get[8])
    for i in range(9, 15):
        setter(14 - i, 8, get[i])
    for i in range(8):
        setter(size - 1 - i, 8, get[i])
    for i in range(8, 15):
        setter(8, size - 15 + i, get[i])
    setter(8, size - 8, True)


def _penalty(m):
    """読み取りにくさの点数（小さいほど良い）"""
    size, score = len(m), 0
    pattern = (True, False, True, True, True, False, True)
    for lines in (m, [list(c) for c in zip(*m)]):
        for line in lines:
            run = 1
            for i in range(1, size + 1):
                if i < size and line[i] == line[i - 1]:
                    run += 1
                else:
                    if run >= 5:
                        score += run - 2
                    run = 1
            wide = [False] * 4 + list(line) + [False] * 4
            for i in range(4, len(wide) - 10):
                if tuple(wide[i:i + 7]) == pattern:
                    if not any(wide[i - 4:i]):
                        score += 40
                    if not any(wide[i + 7:i + 11]):
                        score += 40
    for y in range(size - 1):
        for x in range(size - 1):
            if m[y][x] == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1]:
                score += 3
    total = size * size
    count = sum(sum(row) for row in m)
    score += (abs(count * 20 - total * 10) + total - 1) // total * 10 - 10
    return score


def make_qr(text, ecc="M"):
    """QRコードを計算する。戻り値: (matrix, バージョン, 実際の誤り訂正レベル)

    matrix[y][x] が True のマスが黒。上の行が y=0。長すぎるときは ValueError。
    """
    for ver in range(1, MAX_VERSION + 1):
        bits = _encode_bits(text, ver)
        if len(bits) <= _data_codewords(ver, ecc) * 8:
            break
    else:
        raise ValueError("too long")
    # 同じ大きさのまま強くできるなら、欠けに強いほうを使う
    for better in "MQH":
        if "LMQH".index(better) > "LMQH".index(ecc) and len(bits) <= _data_codewords(ver, better) * 8:
            ecc = better

    capacity = _data_codewords(ver, ecc) * 8
    bits += [0] * min(4, capacity - len(bits))
    bits += [0] * (-len(bits) % 8)
    data = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pads = (0xEC, 0x11)
    data += [pads[i % 2] for i in range(capacity // 8 - len(data))]
    stream = _add_ecc(data, ver, ecc)

    dark, used, setter = _draw_function_patterns(ver)
    size = len(dark)
    _draw_format(size, setter, ecc, 0)      # 場所を確保する（値は後で書き直す）

    index, total = 0, len(stream) * 8
    for right in (c if c > 6 else c - 1 for c in range(size - 1, 0, -2)):
        upward = (right + 1) & 2 == 0
        for step in range(size):
            for x in (right, right - 1):
                y = size - 1 - step if upward else step
                if not used[y][x] and index < total:
                    dark[y][x] = bool(stream[index >> 3] >> (7 - (index & 7)) & 1)
                    index += 1

    best = None
    for mask, rule in enumerate(_MASKS):
        trial = [[dark[y][x] ^ (not used[y][x] and rule(x, y)) for x in range(size)] for y in range(size)]

        def _set_trial(x, y, value, grid=trial):
            grid[y][x] = bool(value)

        _draw_format(size, _set_trial, ecc, mask)
        score = _penalty(trial)
        if best is None or score < best[0]:
            best = (score, trial)
    return best[1], ver, ecc


def wifi_text(ssid, password, security, hidden):
    """スマホが読み取れる Wi-Fi 接続用の文字列"""
    def _escape(value):
        return "".join("\\" + c if c in '\\;,:"' else c for c in value)

    parts = f"WIFI:T:{security};S:{_escape(ssid)};"
    if security != "nopass":
        parts += f"P:{_escape(password)};"
    return parts + ("H:true;;" if hidden else ";")


# ================================================================ 形状
def trace_regions(matrix, inset):
    """黒いマスのつながりごとに輪郭を求める

    戻り値: [[外側の輪郭, 穴, 穴, ...], ...]  座標はマス単位で、y は上向き。
    角だけで接するマスが線でつながって壊れた立体にならないよう、輪郭を inset だけ内側へ寄せる。
    """
    size = len(matrix)
    black = {(x, size - 1 - y) for y in range(size) for x in range(size) if matrix[y][x]}
    regions, seen = [], set()
    for start in sorted(black):
        if start in seen:
            continue
        cells, stack = {start}, [start]
        while stack:
            x, y = stack.pop()
            for near in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if near in black and near not in cells:
                    cells.add(near)
                    stack.append(near)
        seen |= cells

        # 黒を左に見ながら進む辺 (始点x, 始点y, 向きx, 向きy)
        edges = set()
        for x, y in cells:
            if (x, y - 1) not in cells:
                edges.add((x, y, 1, 0))
            if (x + 1, y) not in cells:
                edges.add((x + 1, y, 0, 1))
            if (x, y + 1) not in cells:
                edges.add((x + 1, y + 1, -1, 0))
            if (x - 1, y) not in cells:
                edges.add((x, y + 1, 0, -1))

        loops, rest = [], set(edges)
        while rest:
            first = edge = min(rest)
            path = []
            while True:
                path.append(edge)
                rest.discard(edge)
                x, y, dx, dy = edge
                # 分かれ道では左を優先し、同じマスの周りを回り続ける
                edge = next(e for e in (
                    (x + dx, y + dy, -dy, dx), (x + dx, y + dy, dx, dy), (x + dx, y + dy, dy, -dx)
                ) if e in edges)
                if edge == first:
                    break
            corners = []
            for k, (x, y, dx, dy) in enumerate(path):
                bx, by = path[k - 1][2:]
                if (bx, by) != (dx, dy):
                    # 進行方向の左が黒なので、左へ inset だけ寄せる
                    corners.append((x - (by + dy) * inset, y + (bx + dx) * inset))
            loops.append(corners)
        area = [sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(c, c[1:] + c[:1])) for c in loops]
        order = sorted(range(len(loops)), key=lambda i: -area[i])
        regions.append([loops[i] for i in order])
    return regions


def make_code_solids(matrix, module, z, height):
    solids = []
    up = FreeCAD.Vector(0, 0, height)
    for loops in trace_regions(matrix, min(0.02, module * 0.02) / module):
        wires = []
        for loop in loops:
            pts = [FreeCAD.Vector(x * module, y * module, z) for x, y in loop]
            wires.append(Part.makePolygon(pts + [pts[0]]))
        face = Part.Face(wires[0]) if len(wires) == 1 else Part.makeFace(wires, "Part::FaceMakerBullseye")
        solids.append(face.extrude(up))
    return solids


def make_plate(x, y, width, depth, thickness, radius):
    plate = Part.makeBox(width, depth, thickness, FreeCAD.Vector(x, y, -thickness))
    radius = min(radius, width / 2.0 - 0.1, depth / 2.0 - 0.1)
    if radius > 0.05:
        corners = [e for e in plate.Edges
                   if abs(e.Vertexes[0].Point.z - e.Vertexes[-1].Point.z) > thickness * 0.5]
        plate = plate.makeFillet(radius, corners)
    return plate


# ================================================================ 画面
class QRCodeDialog(TranslatedDialog):
    def __init__(self, parent=None):
        super(QRCodeDialog, self).__init__(parent)
        self.setWindowTitle(_t("QRコードプレート作成", "QR Code Plate Maker"))
        self.matrix = None
        layout = QtWidgets.QHBoxLayout(self)

        # 左: 入力
        left = QtWidgets.QVBoxLayout()
        self.combo_kind = QtWidgets.QComboBox()
        self.combo_kind.addItems([_t("URL・文章", "URL / text"), "Wi-Fi"])
        left.addWidget(self.combo_kind)

        self.edit_text = QtWidgets.QPlainTextEdit()
        self.edit_text.setPlainText("https://www.freecad-horilab.com/")
        self.edit_text.setMaximumHeight(90)
        left.addWidget(self.edit_text)

        self.wifi_box = QtWidgets.QWidget()
        wifi = QtWidgets.QFormLayout(self.wifi_box)
        wifi.setContentsMargins(0, 0, 0, 0)
        self.edit_ssid = QtWidgets.QLineEdit()
        self.edit_pass = QtWidgets.QLineEdit()
        self.combo_sec = QtWidgets.QComboBox()
        self.combo_sec.addItems(["WPA / WPA2 / WPA3", "WEP", _t("パスワードなし", "No password")])
        self.chk_hidden = QtWidgets.QCheckBox(_t("一覧に出ない（非公開の）Wi-Fi", "Hidden network"))
        wifi.addRow(_t("Wi-Fiの名前 (SSID):", "Network name (SSID):"), self.edit_ssid)
        wifi.addRow(_t("パスワード:", "Password:"), self.edit_pass)
        wifi.addRow(_t("種類:", "Security:"), self.combo_sec)
        wifi.addRow(self.chk_hidden)
        warn = QtWidgets.QLabel(_t(
            "※パスワードは、QRコードを読み取った人なら誰でも見られます。",
            "Anyone who scans the code can see the password."
        ))
        warn.setWordWrap(True)
        warn.setStyleSheet("color: #b34700;")
        wifi.addRow(warn)
        left.addWidget(self.wifi_box)

        form = QtWidgets.QFormLayout()
        self.combo_ecc = QtWidgets.QComboBox()
        self.combo_ecc.addItems([
            _t("弱 (約7%まで欠けても読める)", "Low (recovers about 7%)"),
            _t("標準 (約15%)", "Medium (about 15%)"),
            _t("強 (約25%)", "Quartile (about 25%)"),
            _t("最強 (約30%)", "High (about 30%)"),
        ])
        self.combo_ecc.setCurrentIndex(1)
        form.addRow(_t("欠け・汚れへの強さ:", "Error correction:"), self.combo_ecc)

        def _spin(label, value, low, high, step):
            spin = QtWidgets.QDoubleSpinBox()
            spin.setDecimals(1)
            spin.setRange(low, high)
            spin.setSingleStep(step)
            spin.setValue(value)
            spin.setSuffix(" mm")
            spin.valueChanged.connect(self.update_status)
            form.addRow(label, spin)
            return spin

        self.spin_module = _spin(_t("1マスの大きさ:", "Module size:"), 1.6, 0.4, 100.0, 0.1)
        self.combo_style = QtWidgets.QComboBox()
        self.combo_style.addItems([
            _t("黒いマスを盛り上げる", "Raised dark modules"),
            _t("板に埋め込んで平らにする（多色プリンター向き）", "Flush inlay (for multi-color printers)"),
        ])
        self.combo_style.currentIndexChanged.connect(self.update_status)
        form.addRow(_t("作り方:", "Style:"), self.combo_style)
        self.spin_height = _spin(_t("黒いマスの厚み:", "Dark module height:"), 0.8, 0.2, 50.0, 0.1)
        self.spin_thick = _spin(_t("白い板の厚み:", "Plate thickness:"), 2.0, 0.6, 100.0, 0.5)
        self.spin_radius = _spin(_t("板の角の丸み:", "Plate corner radius:"), 3.0, 0.0, 50.0, 0.5)
        self.edit_label = QtWidgets.QLineEdit()
        self.edit_label.setPlaceholderText(_t("例: Hori Lab（空欄なら入れない）", "e.g. Hori Lab (optional)"))
        self.edit_label.textChanged.connect(self.update_status)
        form.addRow(_t("下に入れる文字:", "Text below the code:"), self.edit_label)
        left.addLayout(form)
        left.addStretch(1)
        layout.addLayout(left, 3)

        # 右: QRコードの表示とボタン
        right = QtWidgets.QVBoxLayout()
        self.lbl_image = QtWidgets.QLabel()
        self.lbl_image.setFixedSize(340, 340)
        self.lbl_image.setStyleSheet("background-color: white; border: 1px solid #aaaaaa;")
        right.addWidget(self.lbl_image)
        self.lbl_status = QtWidgets.QLabel()
        self.lbl_status.setWordWrap(True)
        right.addWidget(self.lbl_status)
        right.addStretch(1)

        self.btn_make = QtWidgets.QPushButton(_t("立体にする", "Create 3D model"))
        self.btn_make.setStyleSheet(
            "background-color: #007ACC; color: white; font-weight: bold; padding: 10px;"
        )
        self.btn_make.clicked.connect(self.accept)
        right.addWidget(self.btn_make)
        row = QtWidgets.QHBoxLayout()
        self.btn_save = QtWidgets.QPushButton(_t("画像で保存 (PNG)", "Save as image (PNG)"))
        self.btn_save.clicked.connect(self.on_save_image)
        btn_close = QtWidgets.QPushButton(_t("閉じる", "Close"))
        btn_close.clicked.connect(self.reject)
        row.addWidget(self.btn_save, 2)
        row.addWidget(btn_close, 1)
        right.addLayout(row)
        layout.addLayout(right, 2)

        self.combo_kind.currentIndexChanged.connect(self.update_code)
        self.edit_text.textChanged.connect(self.update_code)
        self.edit_ssid.textChanged.connect(self.update_code)
        self.edit_pass.textChanged.connect(self.update_code)
        self.combo_sec.currentIndexChanged.connect(self.update_code)
        self.chk_hidden.toggled.connect(self.update_code)
        self.combo_ecc.currentIndexChanged.connect(self.update_code)
        self.update_code()

    def _payload(self):
        """(QRコードに入れる文字, 足りない入力の案内)"""
        if self.combo_kind.currentIndex() == 0:
            text = self.edit_text.toPlainText().strip()
            return text, "" if text else _t("URLか文章を入力してください。", "Please enter a URL or text.")
        security = ("WPA", "WEP", "nopass")[self.combo_sec.currentIndex()]
        ssid, password = self.edit_ssid.text(), self.edit_pass.text()
        if not ssid:
            return "", _t("Wi-Fiの名前を入力してください。", "Please enter the network name.")
        if security != "nopass" and not password:
            return "", _t("パスワードを入力してください。", "Please enter the password.")
        return wifi_text(ssid, password, security, self.chk_hidden.isChecked()), ""

    def update_code(self, *_args):
        """入力が変わるたびに QRコードを作り直して表示する"""
        is_wifi = self.combo_kind.currentIndex() == 1
        self.edit_text.setVisible(not is_wifi)
        self.wifi_box.setVisible(is_wifi)
        self.edit_pass.setEnabled(self.combo_sec.currentIndex() != 2)

        self.matrix = None
        text, self.problem = self._payload()
        if not self.problem:
            try:
                self.matrix, self.version, self.ecc = make_qr(text, "LMQH"[self.combo_ecc.currentIndex()])
            except ValueError:
                self.problem = _t(
                    "文字が長すぎます。短いURLにするか、欠けへの強さを弱くしてください。",
                    "Too long. Use a shorter URL or lower the error correction."
                )
        if self.matrix is None:
            self.lbl_image.clear()
        else:
            self.lbl_image.setPixmap(QtGui.QPixmap.fromImage(self.render_image(340)))
            self.lbl_image.setAlignment(QtCore.Qt.AlignCenter)
        self.btn_make.setEnabled(self.matrix is not None)
        self.btn_save.setEnabled(self.matrix is not None)
        self.update_status()

    def render_image(self, pixels):
        """余白付きの白黒画像。1マスを同じ画素数にそろえて、にじみを防ぐ"""
        size = len(self.matrix)
        scale = max(1, pixels // (size + QUIET * 2))
        side = (size + QUIET * 2) * scale
        image = QtGui.QImage(side, side, QtGui.QImage.Format_RGB32)
        image.fill(QtGui.QColor(255, 255, 255))
        painter = QtGui.QPainter(image)
        for y, line in enumerate(self.matrix):
            for x, is_dark in enumerate(line):
                if is_dark:
                    painter.fillRect((x + QUIET) * scale, (y + QUIET) * scale, scale, scale,
                                     QtGui.QColor(0, 0, 0))
        painter.end()
        return image

    def update_status(self, *_args):
        if not hasattr(self, "problem"):
            return
        if self.matrix is None:
            self.lbl_status.setStyleSheet("color: #c00000; font-weight: bold;")
            self.lbl_status.setText(self.problem)
            return
        v = self.get_values()
        size = len(self.matrix)
        width, depth, _ = plate_size(size, v)
        percent = {"L": 7, "M": 15, "Q": 25, "H": 30}[self.ecc]
        lines = [_t(
            f"{size} × {size} マス ／ 板の大きさ {width:.1f} × {depth:.1f} mm ／ 約{percent}%まで欠けても読めます",
            f"{size} x {size} modules / plate {width:.1f} x {depth:.1f} mm / recovers about {percent}%"
        )]
        if v["module"] < 1.0:
            lines.append(_t(
                "1マスが1 mmより小さいと、一般的な3Dプリンターではつぶれることがあります。",
                "Modules under 1 mm may not print clearly on common 3D printers."
            ))
        lines.append(_t(
            "立体にする前に、この画面をスマホで読み取って確認できます。",
            "Scan this preview with a phone to check it before making the 3D model."
        ))
        self.lbl_status.setStyleSheet("color: #0055aa;")
        self.lbl_status.setText("\n".join(lines))

    def on_save_image(self):
        if self.matrix is None:
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, _t("画像の保存", "Save image"), "qrcode.png", "PNG (*.png)"
        )
        if not path:
            return
        if not path.lower().endswith(".png"):
            path += ".png"
        if self.render_image(1200).save(path):
            QtWidgets.QMessageBox.information(
                self, _t("完了", "Completed"), _t(f"保存しました:\n{path}", f"Saved:\n{path}"))
        else:
            QtWidgets.QMessageBox.critical(
                self, _t("エラー", "Error"), _t(f"保存できませんでした:\n{path}", f"Could not save:\n{path}"))

    def get_values(self):
        return {
            "module": self.spin_module.value(), "height": self.spin_height.value(),
            "thickness": self.spin_thick.value(), "radius": self.spin_radius.value(),
            "inlay": self.combo_style.currentIndex() == 1,
            "label": self.edit_label.text().strip(),
        }


def plate_size(size, v):
    """(幅, 奥行き, 文字の欄の高さ)"""
    width = (size + QUIET * 2) * v["module"]
    band = width * 0.16 if v["label"] else 0.0
    return width, width + band, band


# ================================================================ コマンド
class Tool_MakeQRCode:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "qrcode.png").replace("\\", "/"),
            "MenuText": "QRコードプレート作成",
            "ToolTip": "URL・文章・Wi-Fiの設定からQRコードを作り、ボタン1つで立体のプレートにします",
        }

    def _label_solids(self, text, width, band, z, height):
        """QRコードの下に入れる文字。幅に収まるように大きさを合わせる"""
        from Tool.TextStamp.Make3DText import Tool_Make3DText

        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        font = os.path.join(base_dir, "fonts", "M_PLUS_1p", "MPLUS1p-Bold.ttf")
        faces, box = Tool_Make3DText()._build_multiline_text_faces(text, font, band * 0.7, 1.2, 0)
        if not faces or box is None or box.XLength <= 0 or box.YLength <= 0:
            raise ValueError(_t("下に入れる文字を立体にできませんでした。", "The text could not be converted."))
        scale = min(1.0, width * 0.86 / box.XLength, band * 0.72 / box.YLength)
        matrix = FreeCAD.Matrix()
        matrix.scale(scale, scale, 1.0)
        solids = []
        for face in faces:
            face = face.transformGeometry(matrix)
            face.translate(FreeCAD.Vector(width / 2.0, band * 0.62, z))
            solids.append(face.extrude(FreeCAD.Vector(0, 0, height)))
        return solids

    def build_shapes(self, matrix, v, progress=None):
        """(白い板, 黒い部分) を作る。板の上面が z=0、左下の角が原点"""
        width, depth, band = plate_size(len(matrix), v)
        height = v["height"]
        z = 0.0
        if v["inlay"]:
            height = min(height, v["thickness"] - 0.2)
            z = -height
        solids = make_code_solids(matrix, v["module"], z, height)
        for solid in solids:
            solid.translate(FreeCAD.Vector(QUIET * v["module"], QUIET * v["module"] + band, 0))
        if v["label"]:
            solids += self._label_solids(v["label"], width, band, z, height)
        if progress:
            progress(60, _t("板を作っています...", "Making the plate..."))
        plate = make_plate(0, 0, width, depth, v["thickness"], v["radius"])
        if v["inlay"]:
            plate = plate.cut(solids)
        if plate.isNull() or not plate.Solids:
            raise ValueError(_t("板を作れませんでした。", "The plate could not be created."))
        return plate, Part.makeCompound(solids)

    def create(self, matrix, v):
        doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("QRCode")
        doc.openTransaction("CreateQRCode")
        begin_parts(doc)
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=_t("QRコードプレート作成", "QR Code Plate Maker"),
                    initial_text=_t("QRコードを立体にしています...", "Creating the 3D code...")
                )
                plate, code = self.build_shapes(matrix, v, bar.update)
                for name, label, shape, color in (
                    ("QR_Plate", _t("QR_白い板", "QR_Plate"), plate, (1.0, 1.0, 1.0)),
                    ("QR_Code", _t("QR_黒い部分", "QR_Code"), code, (0.05, 0.05, 0.05)),
                ):
                    obj = doc.addObject("Part::Feature", name)
                    obj.Shape = shape
                    obj.Label = label
                    if getattr(obj, "ViewObject", None) is not None:
                        obj.ViewObject.ShapeColor = color
                        obj.ViewObject.DisplayMode = "Shaded"
                bundle_parts(doc, "QRコードプレート")
                doc.commitTransaction()
                doc.recompute()
                bar.update(100, translate_text("完了！", get_language()))
        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"MakeQRCode: {e}\n")
            QtWidgets.QMessageBox.critical(
                None, _t("エラー", "Error"),
                _t(f"QRコードの作成中にエラーが発生しました:\n{e}",
                   f"An error occurred while creating the QR code:\n{e}")
            )
            return False

        gui_doc = FreeCADGui.ActiveDocument
        if gui_doc is not None and hasattr(gui_doc.ActiveView, "fitAll"):
            gui_doc.ActiveView.viewTop()
            gui_doc.ActiveView.fitAll()
        return True

    def Activated(self):
        dlg = QRCodeDialog(parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or getattr(dlg, "exec_", None)
        if run() != QtWidgets.QDialog.Accepted or dlg.matrix is None:
            return
        self.create(dlg.matrix, dlg.get_values())


FreeCADGui.addCommand("Ring_MakeQRCode", Tool_MakeQRCode())

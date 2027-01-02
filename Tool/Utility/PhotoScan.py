# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Utility/PhotoScan.py
"""スマホの写真から小物を立体にする（方眼付きカッティングマットを使う）

計算は Core/PhotoScanEngine.py で行う。写真は外部に送らない。
"""
import hashlib
import json
import os

import FreeCAD
import FreeCADGui

import Core.Progress as Progress
from Core.Controller import TranslatedDialog
from Core.Language import tr as _t
from Core.PackageInstaller import ensure_packages
from Core.QtCompat import QtCore, QtGui, QtWidgets

PROJECT = "ring_photo_scan.json"
EXTS = (".jpg", ".jpeg", ".png")
_window = None       # 開いている間に破棄されないよう保持する


def _center():
    """PySide2 / PySide6 のどちらでも整数で渡せる、中央揃えの指定"""
    flag = QtCore.Qt.AlignCenter
    return int(getattr(flag, "value", flag))


class Photo:
    def __init__(self, path):
        self.path = path
        self.name = os.path.basename(path)
        self.image = None
        self.focal = 0.0
        self.features = None
        self.corners = None      # 枠の四隅 [[x, y] x 4]。写真の外でもよい
        self.camera = None
        self.mask = None
        self.score = 0.0
        self.strength = 50
        self.use = True

    def ready(self):
        return self.use and self.camera is not None and self.mask is not None and bool(self.mask.any())


class PhotoCanvas(QtWidgets.QWidget):
    """写真と方眼を表示し、四隅の丸をドラッグして合わせる"""
    changed = QtCore.Signal()

    def __init__(self, dialog):
        super(PhotoCanvas, self).__init__(dialog)
        self.dialog = dialog
        self.photo = None
        self.pixmap = None
        self.zoom = 0.72
        self.grabbed = -1
        self.setMinimumSize(560, 460)
        self.setMouseTracking(True)

    def set_photo(self, photo):
        self.photo = photo
        self.pixmap = None
        if photo is not None and photo.image is not None:
            rgb = photo.image[:, :, ::-1].copy()
            h, w = rgb.shape[:2]
            image = QtGui.QImage(rgb.tobytes(), w, h, w * 3, QtGui.QImage.Format_RGB888).copy()
            self.pixmap = QtGui.QPixmap.fromImage(image)
        self.update()

    def _scale(self):
        h, w = self.photo.image.shape[:2]
        scale = min(self.width() / float(w), self.height() / float(h)) * self.zoom
        return scale, (self.width() - w * scale) / 2.0, (self.height() - h * scale) / 2.0

    def _screen(self, x, y):
        scale, ox, oy = self._scale()
        return QtCore.QPointF(x * scale + ox, y * scale + oy)

    @staticmethod
    def _event_pos(event):
        return event.position() if hasattr(event, "position") else QtCore.QPointF(event.pos())

    def paintEvent(self, _event):
        painter = QtGui.QPainter(self)
        painter.fillRect(self.rect(), QtGui.QColor(60, 63, 68))
        if self.pixmap is None:
            painter.setPen(QtGui.QColor(230, 230, 230))
            painter.drawText(self.rect(), _center(), _t(
                "「写真のフォルダを開く」を押してください", "Click \"Open photo folder\""))
            painter.end()
            return
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        scale, ox, oy = self._scale()
        h, w = self.photo.image.shape[:2]
        painter.drawPixmap(QtCore.QRectF(ox, oy, w * scale, h * scale), self.pixmap,
                           QtCore.QRectF(0, 0, w, h))

        painter.setPen(QtGui.QPen(QtGui.QColor(255, 60, 60), 1.2))
        for line in self.dialog.grid_lines(self.photo):
            painter.drawPolyline(QtGui.QPolygonF([self._screen(x, y) for x, y in line]))
        painter.setPen(QtGui.QPen(QtGui.QColor(0, 230, 255), 3))
        for outline in self.dialog.outlines(self.photo):
            painter.drawPolygon(QtGui.QPolygonF([self._screen(x, y) for x, y in outline]))

        font = painter.font()
        font.setBold(True)
        painter.setFont(font)
        for i, (x, y) in enumerate(self.photo.corners):
            p = self._screen(x, y)
            painter.setPen(QtGui.QPen(QtGui.QColor(20, 20, 20), 2))
            painter.setBrush(QtGui.QColor(255, 220, 0) if i == 0 else QtGui.QColor(255, 255, 255))
            painter.drawEllipse(p, 11, 11)
            painter.drawText(QtCore.QRectF(p.x() - 11, p.y() - 11, 22, 22), _center(), str(i + 1))
        painter.end()

    def mousePressEvent(self, event):
        if self.pixmap is None:
            return
        pos = self._event_pos(event)
        best = 22.0
        for i, (x, y) in enumerate(self.photo.corners):
            p = self._screen(x, y)
            distance = ((p.x() - pos.x()) ** 2 + (p.y() - pos.y()) ** 2) ** 0.5
            if distance < best:
                best, self.grabbed = distance, i

    def mouseMoveEvent(self, event):
        if self.grabbed < 0 or self.pixmap is None:
            return
        pos = self._event_pos(event)
        scale, ox, oy = self._scale()
        self.photo.corners[self.grabbed] = [(pos.x() - ox) / scale, (pos.y() - oy) / scale]
        self.photo.camera, self.photo.mask, self.photo.score = None, None, 0.0
        self.update()

    def mouseReleaseEvent(self, _event):
        if self.grabbed >= 0:
            self.grabbed = -1
            self.changed.emit()

    def wheelEvent(self, event):
        self.zoom = max(0.2, min(4.0, self.zoom * (1.12 if event.angleDelta().y() > 0 else 1 / 1.12)))
        self.update()


class PhotoScanDialog(TranslatedDialog):
    def __init__(self, engine, parent=None):
        super(PhotoScanDialog, self).__init__(parent)
        self.engine = engine
        self.photos = []
        self.index = -1
        self.folder = ""
        self.setWindowTitle(_t("写真から3Dスキャン", "Photo to 3D Scan"))
        self.resize(1080, 700)
        layout = QtWidgets.QHBoxLayout(self)

        left = QtWidgets.QVBoxLayout()
        self.btn_open = QtWidgets.QPushButton(_t("写真のフォルダを開く", "Open photo folder"))
        self.btn_open.setStyleSheet("font-weight: bold; padding: 7px;")
        self.btn_open.clicked.connect(self.on_open)
        left.addWidget(self.btn_open)
        self.list = QtWidgets.QListWidget()
        self.list.setMaximumWidth(170)
        self.list.currentRowChanged.connect(self.on_select)
        left.addWidget(self.list, 1)
        layout.addLayout(left)

        middle = QtWidgets.QVBoxLayout()
        self.canvas = PhotoCanvas(self)
        self.canvas.changed.connect(self.refresh)
        middle.addWidget(self.canvas, 1)
        self.lbl_photo = QtWidgets.QLabel()
        self.lbl_photo.setWordWrap(True)
        middle.addWidget(self.lbl_photo)
        layout.addLayout(middle, 1)

        right = QtWidgets.QVBoxLayout()
        guide = QtWidgets.QLabel(_t(
            "<b>1.</b> 物の高さを入れて、<b>「全部の写真を自動で合わせる」</b>を押します。<br>"
            "<b>2.</b> ○の写真を見て、赤い線が方眼、水色の線が物の輪郭と重なっていれば完了です。"
            "おかしい写真は「この写真を使う」を外します。<br>"
            "<b>3.</b>「立体を作る」を押します。",
            "<b>1.</b> Enter the object height and click <b>\"Align all photos automatically\"</b>.<br>"
            "<b>2.</b> Check the photos marked ○: red lines on the grid, light-blue line on the object. "
            "Turn off any photo that looks wrong.<br>"
            "<b>3.</b> Click \"Create 3D model\"."
        ))
        guide.setWordWrap(True)
        right.addWidget(guide)
        form = QtWidgets.QFormLayout()

        def _int(label, value, low, high, suffix, slot):
            spin = QtWidgets.QSpinBox()
            spin.setRange(low, high)
            spin.setValue(value)
            spin.setSuffix(suffix)
            spin.setKeyboardTracking(False)
            spin.valueChanged.connect(slot)
            form.addRow(label, spin)
            return spin

        self.spin_w = _int(_t("方眼の枠・横:", "Grid frame, width:"), 140, 50, 900, " mm", self.on_mat_changed)
        self.spin_d = _int(_t("方眼の枠・縦:", "Grid frame, height:"), 210, 50, 900, " mm", self.on_mat_changed)
        self.spin_h = _int(_t("物の高さ（少し大きめに）:", "Object height (a little larger):"), 60, 5, 400, " mm",
                           self.on_height_changed)
        right.addLayout(form)

        self.btn_auto = QtWidgets.QPushButton(_t("全部の写真を自動で合わせる", "Align all photos automatically"))
        self.btn_auto.setStyleSheet("background-color: #2e7d32; color: white; font-weight: bold; padding: 10px;")
        self.btn_auto.clicked.connect(self.on_auto)
        right.addWidget(self.btn_auto)

        hand = QtWidgets.QLabel(_t(
            "<b>この写真だけ直すとき</b>：丸1（黄色）を「CUTTING MAT」の文字の角に、2・3・4を右回りに"
            "方眼の枠の角へ動かして「方眼に合わせる」。",
            "<b>To fix one photo</b>: drag circle 1 (yellow) to the corner with the \"CUTTING MAT\" text and "
            "2, 3, 4 clockwise to the frame corners, then click \"Fit to grid\"."
        ))
        hand.setWordWrap(True)
        right.addWidget(hand)
        row = QtWidgets.QHBoxLayout()
        self.btn_fit = QtWidgets.QPushButton(_t("方眼に合わせる", "Fit to grid"))
        self.btn_fit.clicked.connect(self.on_fit)
        row.addWidget(self.btn_fit)
        self.btn_turn = QtWidgets.QPushButton(_t("向きを180度回す", "Turn 180°"))
        self.btn_turn.clicked.connect(self.on_turn)
        row.addWidget(self.btn_turn)
        right.addLayout(row)

        cut = QtWidgets.QFormLayout()
        self.slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setValue(50)
        self.slider.sliderReleased.connect(self.on_recut)
        cut.addRow(_t("輪郭の広さ:", "Outline size:"), self.slider)
        self.chk_use = QtWidgets.QCheckBox(_t("この写真を使う", "Use this photo"))
        self.chk_use.setChecked(True)
        self.chk_use.toggled.connect(self.on_use)
        cut.addRow(self.chk_use)
        right.addLayout(cut)
        self.btn_next = QtWidgets.QPushButton(_t("次の写真へ", "Next photo"))
        self.btn_next.clicked.connect(self.on_next)
        right.addWidget(self.btn_next)
        right.addStretch(1)

        self.combo_detail = QtWidgets.QComboBox()
        self.combo_detail.addItems([_t("粗い（速い）", "Coarse (fast)"), _t("標準", "Standard"), _t("細かい", "Fine")])
        self.combo_detail.setCurrentIndex(1)
        self.chk_solid = QtWidgets.QCheckBox(_t("ソリッドにも変換する（時間がかかります）", "Also convert to a solid (slow)"))
        make = QtWidgets.QFormLayout()
        make.addRow(_t("細かさ:", "Detail:"), self.combo_detail)
        make.addRow(self.chk_solid)
        right.addLayout(make)
        self.lbl_status = QtWidgets.QLabel()
        self.lbl_status.setWordWrap(True)
        right.addWidget(self.lbl_status)
        self.btn_make = QtWidgets.QPushButton(_t("立体を作る", "Create 3D model"))
        self.btn_make.setStyleSheet("background-color: #007ACC; color: white; font-weight: bold; padding: 10px;")
        self.btn_make.clicked.connect(self.on_make)
        right.addWidget(self.btn_make)
        side = QtWidgets.QWidget()
        side.setLayout(right)
        side.setFixedWidth(320)
        layout.addWidget(side)
        self.refresh()

    # ------------------------------------------------ 状態
    def current(self):
        return self.photos[self.index] if 0 <= self.index < len(self.photos) else None

    def mat(self):
        return float(self.spin_w.value()), float(self.spin_d.value())

    def grid_lines(self, photo):
        """画面に重ねる方眼の線（写真の座標）"""
        import numpy as np
        w, d = self.mat()
        camera = photo.camera
        if camera is None and photo.corners is not None:
            camera = self.engine.camera_from_corners(photo.image.shape, photo.focal, np.array(photo.corners), w, d)
        if camera is None:
            return [[tuple(p) for p in photo.corners] + [tuple(photo.corners[0])]]
        lines = []
        for x in np.arange(0, w + .1, 10):
            lines.append([(x, y, 0) for y in np.linspace(0, d, 12)])
        for y in np.arange(0, d + .1, 10):
            lines.append([(x, y, 0) for x in np.linspace(0, w, 12)])
        result = []
        for line in lines:
            uv, z = camera.project(np.array(line, float))
            if (z > 1).all() and np.abs(uv).max() < 20000:
                result.append(uv.tolist())
        return result

    def outlines(self, photo):
        if photo.mask is None:
            return []
        import cv2
        found = cv2.findContours(photo.mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
        return [c.reshape(-1, 2).tolist() for c in found if len(c) > 2]

    def refresh(self, *_args):
        for i, photo in enumerate(self.photos):
            item = self.list.item(i)
            if item is None:
                continue
            state = _t("使わない", "off") if not photo.use else (
                ("○" if photo.score >= 0.3 else "△") if photo.ready() else _t("未", "-"))
            item.setText(f"{i + 1:>2}  {state}")
            item.setToolTip(photo.name)
        photo = self.current()
        has = photo is not None
        for widget in (self.btn_fit, self.slider, self.chk_use, self.btn_next):
            widget.setEnabled(has)
        count = sum(p.ready() for p in self.photos)
        self.btn_make.setEnabled(count >= 3)
        self.btn_auto.setEnabled(bool(self.photos))
        self.btn_turn.setEnabled(has and photo.camera is not None)
        self.lbl_status.setText(_t(
            f"準備ができた写真: {count} 枚（3枚から作れます。8〜15枚がおすすめ）",
            f"Photos ready: {count} (minimum 3, 8-15 recommended)"
        ))
        if has:
            if photo.camera is None:
                text = _t("丸を枠の角に合わせてから、「方眼に合わせる」を押してください。",
                          "Move the circles to the frame corners, then click \"Fit to grid\".")
            elif photo.score >= 0.3:
                text = _t("方眼と合っています。", "The grid matches.")
            else:
                text = _t("△ ずれているかもしれません。赤い線が方眼と重なっているか見てください。",
                          "This may be misaligned. Check that the red lines match the grid.")
            if photo.camera is not None and (photo.mask is None or not photo.mask.any()):
                text += _t(" 物の輪郭が見つかりません。「輪郭の広さ」を動かしてください。",
                           " No outline was found. Adjust \"Outline size\".")
            self.lbl_photo.setText(f"{photo.name}　{text}")
        self.canvas.update()

    # ------------------------------------------------ 写真
    def on_open(self):
        folder = QtWidgets.QFileDialog.getExistingDirectory(
            self, _t("写真のフォルダを選ぶ", "Select the photo folder"), self.folder)
        if folder:
            self.open_folder(folder)

    def open_folder(self, folder):
        names = sorted(n for n in os.listdir(folder) if n.lower().endswith(EXTS))
        if not names:
            QtWidgets.QMessageBox.information(self, _t("写真がありません", "No photos"), _t(
                "このフォルダに JPG・PNG の写真がありません。", "There are no JPG or PNG photos in this folder."))
            return
        self.folder = folder
        self.photos = [Photo(os.path.join(folder, n)) for n in names]
        self._load_project()
        self.index = -1
        self.list.blockSignals(True)
        self.list.clear()
        self.list.addItems([""] * len(self.photos))
        self.list.blockSignals(False)
        self.list.setCurrentRow(0)
        self.on_select(0)

    def on_select(self, row):
        if not 0 <= row < len(self.photos):
            return
        previous = self.current()
        self.index = row
        photo = self.photos[row]
        try:
            self._prepare(photo, previous)
        except Exception as e:
            photo.use = False
            self.canvas.set_photo(None)
            FreeCAD.Console.PrintError(f"PhotoScan: {photo.name}: {e}\n")
            self.refresh()
            return
        for widget, value in ((self.slider, photo.strength),):
            widget.blockSignals(True)
            widget.setValue(value)
            widget.blockSignals(False)
        self._show_use(photo)
        self.canvas.set_photo(photo)
        self.refresh()

    def _prepare(self, photo, previous=None):
        if photo.image is None:
            photo.image, photo.focal = self.engine.load_photo(photo.path)
        h, w = photo.image.shape[:2]
        if photo.corners is None:
            same = previous is not None and previous.corners is not None and previous.image is not None \
                and previous.image.shape == photo.image.shape
            if same:         # 続けて撮った写真は位置が近いので、前の写真から始める
                photo.corners = [list(p) for p in previous.corners]
            else:
                photo.corners = [[w * .25, h * .2], [w * .75, h * .2], [w * .75, h * .8], [w * .25, h * .8]]

    # ------------------------------------------------ 操作
    def _busy(self, action):
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            return action()
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()

    def _fit(self, photo):
        import numpy as np
        w, d = self.mat()
        start = self.engine.camera_from_corners(photo.image.shape, photo.focal, np.array(photo.corners, float), w, d)
        if start is None:
            return False
        if photo.features is None:
            photo.features = self.engine.grid_features(photo.image)
        best = (self.engine.grid_score(start, photo.features, w, d), start)
        # 丸の位置が少しずれていても合うように、だめなら近くの位置から何度か試す
        rng = np.random.default_rng(0)
        for attempt in range(24):
            if attempt:
                moved = np.array(photo.corners, float) + rng.normal(0, 4.0 + attempt * 0.5, (4, 2))
                start = self.engine.camera_from_corners(photo.image.shape, photo.focal, moved, w, d)
                if start is None:
                    continue
            fitted = self.engine.fit_grid(start, photo.features, w, d)
            best = max(best, (self.engine.grid_score(fitted, photo.features, w, d), fitted), key=lambda s: s[0])
            if best[0] >= 0.5 or (attempt >= 8 and best[0] >= 0.3):
                break
        photo.score, photo.camera = best
        uv, z = photo.camera.project(np.array([[0, d, 0], [w, d, 0], [w, 0, 0], [0, 0, 0]], float))
        if (z > 1).all():
            photo.corners = uv.tolist()
        self._cut(photo)
        return True

    def _show_use(self, photo):
        self.chk_use.blockSignals(True)
        self.chk_use.setChecked(photo.use)
        self.chk_use.blockSignals(False)

    def _set_camera(self, photo, camera, score):
        import numpy as np
        w, d = self.mat()
        photo.camera, photo.score = camera, score
        uv, z = camera.project(np.array([[0, d, 0], [w, d, 0], [w, 0, 0], [0, 0, 0]], float))
        if (z > 1).all():
            photo.corners = uv.tolist()
        self._cut(photo)

    def _auto_all(self, step):
        """全部の写真を自動で合わせる。step(番号) が False を返したら中止する

        戻り値: (今回合った枚数, 向きが分からない枚数, 合わなかった枚数, 同じ写真の枚数)
        """
        w, d = self.mat()
        seen, items, same, failed = set(), [], 0, 0
        for i, photo in enumerate(self.photos):
            if not step(i):
                break
            try:
                with open(photo.path, "rb") as f:
                    key = hashlib.sha256(f.read()).hexdigest()
                if key in seen:                 # 「(1)」などの付いた、同じ中身の写真
                    photo.use = False
                    same += 1
                    continue
                seen.add(key)
                self._prepare(photo)
                if photo.camera is not None and photo.score >= 0.3:
                    if photo.use:               # すでに合っている写真は、そのまま手本にする
                        items.append((photo, photo.camera, photo.score, True, False))
                    continue
                features = self.engine.grid_features(photo.image)
                found = self.engine.auto_camera(photo.image, photo.focal, features, w, d)
            except Exception as e:
                FreeCAD.Console.PrintWarning(f"PhotoScan: {photo.name}: {e}\n")
                found = None
            if found is None:
                failed += 1
            else:
                items.append((photo,) + tuple(found) + (True,))
        fitted = unsure = 0
        if items:
            settled = self.engine.same_direction([(p.image, c, sure) for p, c, _, sure, _ in items], w, d)
            for (photo, _, score, _, new), (camera, sure) in zip(items, settled):
                if not new:
                    continue
                photo.use = sure
                self._set_camera(photo, camera, score)
                fitted += sure
                unsure += not sure
        return fitted, unsure, failed, same

    def on_auto(self):
        if not self.photos:
            return
        total = len(self.photos)
        box = QtWidgets.QProgressDialog(
            _t("写真を方眼に合わせています...", "Aligning the photos..."), _t("中止", "Cancel"), 0, total, self)
        box.setWindowTitle(_t("自動で合わせる", "Automatic alignment"))
        box.setWindowModality(QtCore.Qt.WindowModal)
        box.setMinimumDuration(0)

        def _step(i):
            box.setLabelText(_t(f"写真を方眼に合わせています... {i + 1} / {total} 枚",
                                f"Aligning the photos... {i + 1} / {total}"))
            box.setValue(i)
            QtWidgets.QApplication.processEvents()
            return not box.wasCanceled()

        try:
            fitted, unsure, failed, same = self._auto_all(_step)
        finally:
            box.close()
            box.deleteLater()
        self._save_project()
        photo = self.current()
        if photo is not None:
            self._show_use(photo)
        self.refresh()
        ready = sum(p.ready() for p in self.photos)
        text = _t(f"{fitted} 枚が自動で合いました（使える写真は合計 {ready} 枚）。",
                  f"{fitted} photos were aligned ({ready} photos are ready in total).")
        if unsure:
            text += _t(f"\n・向きが分からない写真: {unsure} 枚。使わない設定にしました。"
                       "使うときは、黄色の丸1が文字の角にあるか確かめ、逆なら「向きを180度回す」を押してください。",
                       f"\n- Direction unknown: {unsure}. These are turned off. To use one, check that yellow "
                       "circle 1 is at the text corner; if not, click \"Turn 180°\".")
        if failed:
            text += _t(f"\n・合わなかった写真: {failed} 枚。使われないので、そのままで構いません。",
                       f"\n- Not aligned: {failed}. They are simply not used.")
        if same:
            text += _t(f"\n・同じ中身の写真: {same} 枚。使わない設定にしました。",
                       f"\n- Duplicates: {same}. These are turned off.")
        text += _t("\n\n○の写真をいくつか見て、赤と水色の線を確かめてから「立体を作る」を押してください。"
                   if ready >= 3 else
                   "\n\n立体を作るには3枚以上必要です。マットの縁が2辺以上写るように撮ると、合いやすくなります。",
                   "\n\nCheck the red and light-blue lines on a few photos, then click \"Create 3D model\"."
                   if ready >= 3 else
                   "\n\nAt least 3 photos are needed. Photos that show two or more mat edges align best.")
        QtWidgets.QMessageBox.information(self, _t("自動で合わせました", "Automatic alignment"), text)

    def on_turn(self):
        photo = self.current()
        if photo is None or photo.camera is None:
            return
        w, d = self.mat()
        photo.use = True
        self._show_use(photo)
        self._busy(lambda: self._set_camera(photo, self.engine.turn_around(photo.camera, w, d), photo.score))
        self._save_project()
        self.refresh()

    def _cut(self, photo):
        w, d = self.mat()
        photo.mask = self.engine.cut_out(photo.image, photo.camera, w, d, float(self.spin_h.value()), photo.strength)

    def on_fit(self):
        photo = self.current()
        if photo is None:
            return
        photo.use = True
        self._show_use(photo)
        if not self._busy(lambda: self._fit(photo)):
            QtWidgets.QMessageBox.information(self, _t("確認", "Check"), _t(
                "丸の並びが正しくないようです。\n1（黄色）を文字のある角に置き、2・3・4を右回りに置いてください。",
                "The circles seem to be in the wrong order.\nPut 1 (yellow) at the text corner, then 2, 3, 4 clockwise."))
        self._save_project()
        self.refresh()

    def on_recut(self, *_args):
        photo = self.current()
        if photo is None:
            return
        photo.strength = self.slider.value()
        if photo.camera is not None:
            self._busy(lambda: self._cut(photo))
        self._save_project()
        self.refresh()

    def on_height_changed(self, *_args):
        """高さは輪郭を探す範囲に使うので、合わせ終えた写真をすべて切り抜き直す"""
        def _all():
            for photo in self.photos:
                if photo.camera is not None:
                    self._cut(photo)

        if self.photos:
            self._busy(_all)
            self._save_project()
        self.refresh()

    def on_mat_changed(self, *_args):
        for photo in self.photos:
            photo.camera, photo.mask, photo.score = None, None, 0.0
        self.refresh()

    def on_use(self, checked):
        photo = self.current()
        if photo is not None:
            photo.use = bool(checked)
            self._save_project()
            self.refresh()

    def on_next(self):
        if self.index + 1 < len(self.photos):
            self.list.setCurrentRow(self.index + 1)

    # ------------------------------------------------ 作業の保存（写真と同じフォルダ）
    def _save_project(self):
        data = {"version": 1, "width": self.spin_w.value(), "depth": self.spin_d.value(),
                "height": self.spin_h.value(), "photos": {}}
        for p in self.photos:
            entry = {"use": p.use, "strength": p.strength}
            if p.camera is not None:
                entry.update(corners=p.corners, rot=p.camera.rot.tolist(), move=p.camera.move.tolist(), score=p.score)
            if p.camera is not None or not p.use:
                data["photos"][p.name] = entry
        try:
            with open(os.path.join(self.folder, PROJECT), "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
        except OSError as e:
            FreeCAD.Console.PrintWarning(f"PhotoScan: {e}\n")

    def _load_project(self):
        path = os.path.join(self.folder, PROJECT)
        if not os.path.isfile(path):
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            for spin, key in ((self.spin_w, "width"), (self.spin_d, "depth"), (self.spin_h, "height")):
                spin.blockSignals(True)
                spin.setValue(int(data[key]))
                spin.blockSignals(False)
            for photo in self.photos:
                entry = data["photos"].get(photo.name)
                if not entry:
                    continue
                photo.use, photo.strength = bool(entry["use"]), int(entry["strength"])
                if "rot" in entry:
                    self._prepare(photo)
                    photo.corners = entry["corners"]
                    photo.score = float(entry["score"])
                    photo.camera = self.engine.Camera(photo.image.shape, photo.focal, entry["rot"], entry["move"])
                    self._cut(photo)
        except Exception as e:
            FreeCAD.Console.PrintWarning(f"PhotoScan: {e}\n")

    # ------------------------------------------------ 立体
    def on_make(self):
        import numpy as np
        ready = [p for p in self.photos if p.ready()]
        if len(ready) < 3:
            return
        w, d = self.mat()
        detail = (2.2, 1.5, 0.9)[self.combo_detail.currentIndex()]
        doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("PhotoScan")
        doc.openTransaction("PhotoScan")
        try:
            import Mesh
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("写真から3Dスキャン", "Photo to 3D Scan"),
                          initial_text=_t("輪郭から立体を削り出しています...", "Carving the model from the outlines..."))
                result = self.engine.carve(
                    [(p.camera, p.mask) for p in ready], w, d, float(self.spin_h.value()), detail,
                    progress=lambda pct: bar.update(pct, _t("立体を計算中...", "Calculating the model...")))
                if result is None:
                    raise ValueError(_t(
                        "すべての写真の輪郭に合う形がありません。位置がずれた写真（△）を外して、もう一度試してください。",
                        "No shape fits all outlines. Turn off misaligned photos and try again."))
                verts, faces = result
                size = np.ptp(verts, axis=0)
                verts = verts - [(verts[:, 0].min() + verts[:, 0].max()) / 2,
                                 (verts[:, 1].min() + verts[:, 1].max()) / 2, verts[:, 2].min()]
                bar.update(80, _t("FreeCADに取り込んでいます...", "Importing into FreeCAD..."))
                mesh = Mesh.Mesh(verts[faces].reshape(-1, 3).tolist())
                obj = doc.addObject("Mesh::Feature", "Photo_Scan")
                obj.Mesh = mesh
                obj.Label = _t("写真スキャン", "Photo_Scan")
                if self.chk_solid.isChecked():
                    bar.update(88, _t("ソリッドに変換しています...", "Converting to a solid..."))
                    self._add_solid(doc, mesh)
                    if getattr(obj, "ViewObject", None) is not None:
                        obj.ViewObject.Visibility = False
                doc.commitTransaction()
                doc.recompute()
        except Exception as e:
            doc.abortTransaction()
            FreeCAD.Console.PrintError(f"PhotoScan: {e}\n")
            QtWidgets.QMessageBox.critical(self, _t("エラー", "Error"), str(e))
            return

        gui_doc = FreeCADGui.ActiveDocument
        if gui_doc is not None and hasattr(gui_doc.ActiveView, "fitAll"):
            gui_doc.ActiveView.viewIsometric()
            gui_doc.ActiveView.fitAll()
        angles = []
        for p in ready:
            x, y, z = p.camera.position() - np.array([w / 2, d / 2, 0])
            angles.append(np.degrees(np.arctan2(z, np.hypot(x, y))))
        text = _t(f"できました: 約 {size[0]:.0f} × {size[1]:.0f} × {size[2]:.0f} mm（{len(ready)}枚から）",
                  f"Done: about {size[0]:.0f} x {size[1]:.0f} x {size[2]:.0f} mm (from {len(ready)} photos)")
        if min(angles) > 20:
            text += _t("\n低い角度（真横に近い）の写真を加えると、高さと上の形が正確になります。",
                       "\nAdd photos taken from a low angle for a more accurate height and top.")
        self.lbl_status.setText(text)

    @staticmethod
    def _add_solid(doc, mesh):
        import Part
        small = mesh.copy()
        if small.CountFacets > 4000:
            small.decimate(0.5, 1.0 - 4000.0 / small.CountFacets)
        shape = Part.Shape()
        shape.makeShapeFromMesh(small.Topology, 0.1)
        solid = Part.makeSolid(Part.Shell(shape.Faces))
        if solid.Volume < 0:
            solid.reverse()
        if solid.isNull() or not solid.isValid():
            raise ValueError(_t("ソリッドに変換できませんでした。チェックを外すと、メッシュとして作れます。",
                                "Could not convert to a solid. Turn the option off to create a mesh."))
        obj = doc.addObject("Part::Feature", "Photo_Scan_Solid")
        obj.Shape = solid
        obj.Label = _t("写真スキャン_ソリッド", "Photo_Scan_Solid")

    def _forget(self):
        global _window
        if _window is self:
            _window = None

    def reject(self):                               # Esc キーでは closeEvent が呼ばれない
        self._forget()
        super(PhotoScanDialog, self).reject()

    def closeEvent(self, event):
        self._forget()
        super(PhotoScanDialog, self).closeEvent(event)


class Tool_PhotoScan:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "photo_scan.png").replace("\\", "/"),
            "MenuText": "写真から3Dスキャン",
            "ToolTip": "カッティングマットの上の小物を周りから撮った写真を読み込み、立体にします",
        }

    def Activated(self):
        global _window
        if not ensure_packages([
            ("numpy", "numpy", "NumPy"),
            ("cv2", "opencv-python-headless", "OpenCV"),
        ]):
            return
        import Core.PhotoScanEngine as engine
        if _window is not None:
            try:
                _window.close()
            except RuntimeError:
                pass
        _window = PhotoScanDialog(engine, parent=FreeCADGui.getMainWindow())
        _window.show()


FreeCADGui.addCommand("Ring_PhotoScan", Tool_PhotoScan())

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/ImportVRM.py
"""VRoid・VRM のキャラクターを、色の付いたメッシュとして読み込む"""
import os

import FreeCAD
import FreeCADGui
import Mesh
import numpy as np

import Core.Progress as Progress
import Core.VRMImport as VRMImport
from Core.Controller import TranslatedDialog
from Core.Language import get_language
from Core.QtCompat import QtCore, QtGui, QtWidgets
from Core.Undo import undo_step


def _t(ja, en):
    return en if get_language() == "English" else ja


def reason_text(reason):
    return {
        "vroid": _t(
            "VRoid Studio の保存ファイル（.vroid）は、VRoid Studio でしか開けない形式です。\n\n"
            "VRoid Studio でキャラクターを開き、右上の書き出しのボタンから「VRMエクスポート」を選んで、\n"
            "できた .vrm ファイルを読み込んでください。",
            "A .vroid file can only be opened by VRoid Studio.\n\n"
            "Open the character in VRoid Studio, choose Export as VRM, and import the .vrm file."),
        "compressed": _t("圧縮された形式なので読めません。圧縮なしで書き出し直してください。",
                         "This file is compressed. Please export it again without compression."),
        "empty": _t("読み込める形が入っていませんでした。", "The file contains no shapes."),
    }.get(reason, _t("VRM・GLB・FVP のファイルではないか、壊れています。", "This is not a valid VRM, GLB or FVP file."))


def decode(data):
    """画像の中身を (縦, 横, 4) の配列にする"""
    image = QtGui.QImage.fromData(data)
    if image.isNull():
        return None
    image = image.convertToFormat(QtGui.QImage.Format_RGBA8888)
    rows = np.frombuffer(image.constBits(), dtype=np.uint8)
    return rows[:image.height() * image.bytesPerLine()].reshape(
        image.height(), image.bytesPerLine())[:, :image.width() * 4].reshape(image.height(), image.width(), 4).copy()


def add_piece(doc, piece, label):
    """部品を1つ、色付きのメッシュとして書類に入れる"""
    points = [FreeCAD.Vector(*p) for p in piece.points.tolist()]
    mesh = Mesh.Mesh((points, [tuple(t) for t in piece.triangles.tolist()]))
    obj = doc.addObject("Mesh::Feature", "Character")
    obj.Label = label
    obj.Mesh = mesh
    t = piece.points[piece.triangles]
    area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
    middle = (piece.colors * area[:, None]).sum(0) / max(area.sum(), 1e-12)
    obj.addProperty("App::PropertyColorList", "FaceColors", "Character", "Color of each triangle")
    obj.FaceColors = [tuple(c) for c in piece.colors.tolist()]
    view = getattr(obj, "ViewObject", None)
    if view is not None:
        view.ShapeColor = tuple(middle.tolist())
        try:
            view.DisplayMode = "Shaded"
            view.Lighting = "Two side"
            if obj.Mesh.CountFacets == len(piece.colors):
                view.Coloring = True            # 三角形ごとの色で表示する
        except Exception as e:
            FreeCAD.Console.PrintWarning(f"ImportVRM: {label}: {e}\n")
    return obj


# ---------------------------------------------------------------- 画面
class ImportVRMDialog(TranslatedDialog):
    def __init__(self, title, models, parent=None):
        super(ImportVRMDialog, self).__init__(parent)
        self.models = models
        self.setWindowTitle(_t("VRoid・VRMを読み込む", "Import VRoid / VRM"))
        self.resize(560, 380)
        layout = QtWidgets.QVBoxLayout(self)
        top = QtWidgets.QHBoxLayout()
        layout.addLayout(top)
        data = models[0][1].thumbnail()
        if data:
            image = QtGui.QPixmap()
            if image.loadFromData(data):
                picture = QtWidgets.QLabel()
                picture.setPixmap(image.scaled(170, 230, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation))
                top.addWidget(picture)
        names = (_t("名前", "Name"), _t("作者", "Author"), _t("使える人", "Allowed users"), _t("商用利用", "Commercial use"),
                 _t("改変", "Modification"), _t("再配布", "Redistribution"), _t("ライセンス", "License"))
        words = {
            "OnlyAuthor": _t("作者だけ", "Author only"), "onlyAuthor": _t("作者だけ", "Author only"),
            "ExplicitlyLicensedPerson": _t("許可された人", "Licensed people"),
            "onlySeparatelyLicensedPerson": _t("許可された人", "Licensed people"),
            "Everyone": _t("だれでも", "Everyone"), "everyone": _t("だれでも", "Everyone"),
            "Disallow": _t("禁止", "Not allowed"), "Allow": _t("できる", "Allowed"),
            "prohibited": _t("禁止", "Not allowed"), "False": _t("禁止", "Not allowed"), "True": _t("できる", "Allowed"),
            "personalNonProfit": _t("個人の非営利だけ", "Personal, non-profit only"),
            "personalProfit": _t("個人ならできる", "Personal use allowed"), "corporation": _t("法人もできる", "Allowed"),
            "Redistribution_Prohibited": _t("再配布は禁止", "Redistribution prohibited"),
        }
        self.about = [f"{names[k]}: {words.get(v, v)}" for k, v in models[0][1].about()]
        box = QtWidgets.QVBoxLayout()
        top.addLayout(box, 1)
        text = QtWidgets.QLabel("\n".join([title, ""] + self.about))    # 中身の文字は、そのまま表示する
        text.setTextFormat(QtCore.Qt.PlainText)
        text.setWordWrap(True)
        box.addWidget(text)
        note = QtWidgets.QLabel(_t("ほかの人が作ったキャラクターは、作者の決まりを守って使ってください。",
                                   "Please follow the author's terms when using someone else's character."))
        note.setWordWrap(True)
        box.addWidget(note)
        box.addStretch(1)

        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        self.combo_pose = QtWidgets.QComboBox()
        known = {"body": _t("作ったポーズ", "The pose you made"), "face": _t("腕を横に広げたポーズ", "Arms spread")}
        self.combo_pose.addItems([known.get(n, n) for n, _ in models])
        if len(models) > 1:
            form.addRow(_t("ポーズ:", "Pose:"), self.combo_pose)
        self.combo_size = QtWidgets.QComboBox()
        self.combo_size.addItems([_t("実物大（服や小物を合わせるとき）", "Real size (to fit clothes and props)"),
                                  _t("高さを決める（人形など）", "Set the height (figures)")])
        self.combo_size.currentIndexChanged.connect(self.refresh)
        form.addRow(_t("大きさ:", "Size:"), self.combo_size)
        self.spin = QtWidgets.QDoubleSpinBox()
        self.spin.setRange(10, 5000)
        self.spin.setDecimals(1)
        self.spin.setValue(150)
        self.spin.setSuffix(" mm")
        form.addRow(_t("高さ:", "Height:"), self.spin)
        self.combo_detail = QtWidgets.QComboBox()
        self.combo_detail.addItems([_t("軽い", "Light"), _t("標準", "Standard"), _t("細かい", "Fine")])
        self.combo_detail.setCurrentIndex(1)
        form.addRow(_t("模様の細かさ:", "Color detail:"), self.combo_detail)
        self.chk_split = QtWidgets.QCheckBox(_t("髪・顔・体・服などに分ける", "Separate hair, face, body and clothes"))
        self.chk_split.setChecked(True)
        form.addRow("", self.chk_split)
        layout.addStretch(1)
        buttons = QtWidgets.QHBoxLayout()
        btn_ok = QtWidgets.QPushButton(_t("読み込む", "Import"))
        btn_ok.setStyleSheet("font-weight: bold; padding: 8px;")
        btn_ok.clicked.connect(self.accept)
        btn_cancel = QtWidgets.QPushButton(_t("キャンセル", "Cancel"))
        btn_cancel.setStyleSheet("padding: 8px;")
        btn_cancel.clicked.connect(self.reject)
        buttons.addWidget(btn_ok, 2)
        buttons.addWidget(btn_cancel, 1)
        layout.addLayout(buttons)
        self.refresh()

    def refresh(self, *_args):
        self.spin.setEnabled(self.combo_size.currentIndex() == 1)


# ---------------------------------------------------------------- コマンド
class Tool_ImportVRM:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "import_vrm.png").replace("\\", "/"),
            "MenuText": "VRoid・VRMを読み込む",
            "ToolTip": "VRoid StudioのキャラクターやVRMのアバターを、色の付いた形として読み込みます",
        }

    def Activated(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            None, _t("キャラクターのファイルを選ぶ", "Choose a character file"), "",
            _t("キャラクター", "Characters") + " (*.vrm *.fvp *.glb *.vroid)")
        if not path:
            return
        title = os.path.splitext(os.path.basename(path))[0]
        try:
            dlg = ImportVRMDialog(title, VRMImport.open_file(path), parent=FreeCADGui.getMainWindow())
            run = getattr(dlg, "exec", None) or dlg.exec_
            if run() != QtWidgets.QDialog.Accepted:
                return
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("VRoid・VRMを読み込む", "Import VRoid / VRM"),
                          initial_text=_t("形と色を読んでいます...", "Reading shapes and colors..."))
                pieces = dlg.models[dlg.combo_pose.currentIndex()][1].pieces(
                    decode, dlg.spin.value() if dlg.combo_size.currentIndex() == 1 else None,
                    dlg.combo_detail.currentIndex(), not dlg.chk_split.isChecked(),
                    lambda done: bar.update(int(done * 60)))
                doc = FreeCAD.ActiveDocument or FreeCAD.newDocument("Character")
                with undo_step(doc, "Import VRM"):
                    group = doc.addObject("App::Part", "Character")
                    group.Label = title
                    group.Label2 = " / ".join(dlg.about)
                    for number, piece in enumerate(pieces, 1):
                        group.addObject(add_piece(doc, piece, _t(piece.ja, piece.en)))
                        bar.update(60 + int(40 * number / len(pieces)))
                    doc.recompute()
                bar.update(100, _t("完了しました", "Done"))
        except VRMImport.UserError as e:
            QtWidgets.QMessageBox.information(None, _t("読み込めません", "Cannot import"), reason_text(e.reason))
            return
        except Exception as e:
            FreeCAD.Console.PrintError(f"ImportVRM: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"読み込めませんでした。\n{e}", f"Could not import.\n{e}"))
            return
        view = FreeCADGui.activeView() if hasattr(FreeCADGui, "activeView") else None
        if view is not None and hasattr(view, "viewFront"):
            view.viewFront()
            FreeCADGui.SendMsgToActiveView("ViewFit")


FreeCADGui.addCommand("Ring_ImportVRM", Tool_ImportVRM())

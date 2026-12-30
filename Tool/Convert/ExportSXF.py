# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Convert/ExportSXF.py
"""作った物を、電子納品の図面 SXF（.sfc / .p21）にする。図の作り方は Jw_cad の書き出しと同じ"""
import os

import FreeCAD
import FreeCADGui

import Core.JwwFile as JwwFile
import Core.Progress as Progress
import Core.SxfFile as SxfFile
from Core.Language import get_language
from Core.QtCompat import QtWidgets
from Tool.Convert.ExportJWW import ExportJWWDialog, Source, bounds, collect_shapes, find_texts, moved, ratio
from Tool.Convert.ExportVR import file_name

LINES = {1: 1, 2: 2, 3: 2, 5: 8}        # Jw_cad の線種 → SXF の線種（実線、破線、一点鎖線）


def _t(ja, en):
    return en if get_language() == "English" else ja


def write_file(path, figures, paper, scale, unit=1.0, keep=False, title="", stage=""):
    """figures は FreeCAD の mm。stage は "D" などの電子納品の文字で、空ならレイヤは元の名前。戻り値: 図形の数"""
    figures = [moved(f, 0, 0, unit) for f in figures]
    place = (0.0, 0.0)
    if not keep:
        x0, y0, x1, y1 = bounds(figures)
        _, wide, high = JwwFile.PAPERS[paper]
        place = (wide / 2.0 - (x0 + x1) / 2.0 / scale, high / 2.0 - (y0 + y1) / 2.0 / scale)
    w = SxfFile.Writer(paper, scale, place, title, _t("部分図-1", "View-1"))
    outline, hidden = _t("外形線", "Outline"), _t("かくれ線", "Hidden")
    for kind, v, name, pen, line in figures:
        width = 0.35 if name == outline else 0.18 if name == hidden else 0.25
        if stage:
            name = f"{stage}-STR-TXT" if kind == "text" else f"{stage}-STR"
        color, line = SxfFile.nearest_color(JwwFile.PENS[pen]), LINES.get(line, 1)
        if kind == "line":
            w.line(*v, name, color, line, width)
        elif kind == "arc":
            w.arc(*v, name, color, line, width)
        elif kind == "curve":
            w.curve(v, name, color, line, width)
        elif kind == "text":
            w.text(v[0], v[1], v[2], v[3], v[4], name, color)
        else:
            w.point(*v, name, color)
    own = os.path.basename(path)
    data = w.p21(own) if path.lower().endswith(".p21") else w.sfc(own)
    with open(path, "wb") as f:
        f.write(data)
    return len(w.items)


class ExportSXFDialog(ExportJWWDialog):
    def __init__(self, source, parent=None):
        super(ExportSXFDialog, self).__init__(source, parent)
        self.setWindowTitle(_t("SXF（電子納品）に書き出す", "Export to SXF"))
        form = self.findChild(QtWidgets.QFormLayout)
        self.combo_kind = QtWidgets.QComboBox()
        self.combo_kind.addItems([_t(".sfc（受け渡し用。小さい）", ".sfc (for exchange, small)"),
                                  _t(".p21（電子納品の正式な形）", ".p21 (official delivery format)")])
        self.stages = ("", "D", "C", "S", "M")
        self.combo_layer = QtWidgets.QComboBox()
        self.combo_layer.addItems([_t("元の名前のまま", "Original names"), _t("設計（D-STR など）", "Design (D-STR...)"),
                                   _t("施工（C-STR など）", "Construction (C-STR...)"), _t("測量（S-STR など）", "Survey (S-STR...)"),
                                   _t("維持管理（M-STR など）", "Maintenance (M-STR...)")])
        form.addRow(_t("形式:", "Format:"), self.combo_kind)
        form.addRow(_t("レイヤ名:", "Layer names:"), self.combo_layer)

    def ending(self):
        return (".sfc", ".p21")[self.combo_kind.currentIndex()]

    def stage(self):
        return self.stages[self.combo_layer.currentIndex()]


# ---------------------------------------------------------------- コマンド
class Tool_ExportSXF:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        return {
            "Pixmap": os.path.join(base_dir, "icons", "export_sxf.png").replace("\\", "/"),
            "MenuText": "SXF（電子納品）に書き出す",
            "ToolTip": "作った物を、用紙と縮尺を選んでSXFの図面（.sfc・.p21）にします。立体は三面図にもできます",
        }

    def Activated(self):
        doc = FreeCAD.ActiveDocument
        chosen = FreeCADGui.Selection.getSelection() if doc else []
        source = Source(collect_shapes(chosen), find_texts(chosen))
        if not (source.solids or source.wires or source.meshes or source.texts):
            QtWidgets.QMessageBox.information(None, _t("物を選んでください", "Select an object"), _t(
                "図面にしたい物を選んでから、もう一度押してください。\nモデル一覧で、Ctrlキーを押しながら複数選べます。",
                "Select what you want to draw, then run this tool again.\nHold Ctrl to select several items."))
            return
        dlg = ExportSXFDialog(source, parent=FreeCADGui.getMainWindow())
        run = getattr(dlg, "exec", None) or dlg.exec_
        if run() != QtWidgets.QDialog.Accepted or not dlg.figures:
            return
        title, end = chosen[0].Label if len(chosen) == 1 else doc.Label, dlg.ending()
        start = os.path.dirname(doc.FileName) if getattr(doc, "FileName", "") else os.path.expanduser("~")
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            None, _t("保存するファイル", "Save as"), os.path.join(start, file_name(title) + end), f"SXF (*{end})")
        if not path:
            return
        if not path.lower().endswith(end):
            path += end
        try:
            with Progress.ProgressManager() as bar:
                bar.start(title=_t("SXF（電子納品）に書き出す", "Export to SXF"),
                          initial_text=_t("書き出しています...", "Exporting..."))
                scale = dlg.scale()
                write_file(path, dlg.figures, dlg.paper(), scale, dlg.unit(), dlg.keep(), title, dlg.stage())
                bar.update(100, _t("完了しました", "Done"))
        except Exception as e:
            FreeCAD.Console.PrintError(f"ExportSXF: {e}\n")
            QtWidgets.QMessageBox.critical(None, _t("エラー", "Error"), _t(
                f"書き出せませんでした。\n{e}", f"Could not export.\n{e}"))
            return
        QtWidgets.QMessageBox.information(None, _t("書き出しました", "Exported"), _t(
            f"{path}\n\n{JwwFile.PAPERS[dlg.paper()][0]}　縮尺 {ratio(scale)}\n\n"
            "納品する前に、発注者が指定するチェックソフトやCADで確かめてください。",
            f"{path}\n\n{JwwFile.PAPERS[dlg.paper()][0]}   Scale {ratio(scale)}\n\n"
            "Before an official delivery, check the file with the software your client requires."))


FreeCADGui.addCommand("Ring_ExportSXF", Tool_ExportSXF())

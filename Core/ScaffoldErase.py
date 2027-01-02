# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/ScaffoldErase.py
"""建てた足場から、2回クリックした部材だけを消す

足場は、部材の種類ごとに1つの物（コンパウンド）にまとめてある。ばらばらの物にすると、数千個になって重いため。
消すときは、クリックした面がまとまりの中の何番目の部材かを調べて、その部材だけを抜いた形に入れ替える。
部材の1つ1つが数量表のどの行を何個使うかは、物の ScaffoldPieces に覚えさせてあり、消した分を足場の数量から引く。
"""
import math
import time

import FreeCAD
import FreeCADGui
import Part

from Core.Language import tr as _t
from Core.QtCompat import QtCore, QtWidgets
from Core.Undo import undo_step

STEP = "EraseScaffoldPart"      # 「元に戻す」に出る名前
QUICK = 0.6                     # 2回のクリックの間の、一番長い時間 [秒]
NEAR = 8                        # 2回のクリックの間に動いてもよい長さ [画素]
_active = None


# ---------------------------------------------------------------- 数量の覚え方
def pack_piece(items):
    """部材1つが使う数量: [(行の番号, 数), ...] を文字にする"""
    return ",".join(f"{row}:{number}" for row, number in items)


def _take_off(lines, piece):
    """足場に覚えさせた数量（ScaffoldList）から、部材1つの分を引く"""
    less = {}
    for item in filter(None, piece.split(",")):
        row, number = item.split(":")
        less[int(row)] = less.get(int(row), 0) + int(number)
    out, n = [], 0
    for line in lines:
        cells = line.split("\t")
        if cells[0] == "row":
            if n in less:
                cells[4] = str(max(0, int(cells[4]) - less[n]))
                line = "\t".join(cells)
            n += 1
        out.append(line)
    return out


# ---------------------------------------------------------------- どの部材かを調べる
def scaffold_of(obj):
    """部材のまとまりが入っている足場"""
    return next((p for p in getattr(obj, "InList", None) or [] if getattr(p, "ScaffoldList", None)), None)


def _pieces(shape):
    """まとまりの中の部材の一覧。向きと位置は、まとまりを基準にする"""
    # copy() は、部材ごとに使い回している形と、画面用の三角形を作り直すので重い。包み直すだけなら、そのまま使える
    shape = Part.makeCompound([shape]).SubShapes[0]
    if not shape.Placement.isIdentity():
        shape.Placement = FreeCAD.Placement()
    return list(shape.SubShapes)


def piece_at(shape, element, point=None):
    """面や辺の名前（Face12 など）から、まとまりの中の何番目の部材かを調べる。分からなければ None"""
    children = list(shape.SubShapes)
    kind = element.rstrip("0123456789")
    names = {"Face": "Faces", "Edge": "Edges", "Vertex": "Vertexes"}
    if kind in names and element[len(kind):]:
        left = int(element[len(kind):])
        for i, child in enumerate(children):
            left -= len(getattr(child, names[kind]))
            if left <= 0:
                return i
        return None
    if point is None:
        return None
    best = (math.inf, None)                         # 面の名前が取れないときは、クリックした点に一番近い部材
    spot = Part.Vertex(point)
    reach = shape.BoundBox.DiagonalLength * 1e-3
    for i, child in enumerate(children):
        box = child.BoundBox
        box.enlarge(reach)
        if box.isInside(point):
            best = min(best, (child.distToShape(spot)[0], i))
    return best[1]


def erase(obj, index):
    """まとまり obj の、index 番目の部材を消す。戻り値: 数量も直せたか"""
    doc, box = obj.Document, scaffold_of(obj)
    children, place = _pieces(obj.Shape), FreeCAD.Placement(obj.Placement)
    pieces = list(getattr(obj, "ScaffoldPieces", None) or [])
    known = len(pieces) == len(children) and box is not None
    with undo_step(doc, STEP):
        if known:
            box.ScaffoldList = _take_off(box.ScaffoldList, pieces.pop(index))
        del children[index]
        if children:
            shape = Part.makeCompound(children)
            shape.Placement = place
            obj.Shape = shape
            if known:
                obj.ScaffoldPieces = pieces
        else:
            doc.removeObject(obj.Name)
    doc.recompute()
    return known


# ---------------------------------------------------------------- 画面
class Eraser(QtWidgets.QDialog):
    """小さな窓を出している間だけ、2回クリックした部材を消す。show_list = 数量の一覧を出す働き"""
    def __init__(self, box, show_list, parent=None):
        super(Eraser, self).__init__(parent, QtCore.Qt.Tool)
        self.doc, self.box, self.show_list = box.Document.Name, box.Name, show_list
        # 消した数を done という名前にしない。Qt の、窓を閉じる命令と同じ名前なので、窓が閉じなくなる
        self.view, self.calls, self.clicks, self.quiet, self.erased = None, [], {}, 0.0, 0
        self.setWindowTitle(_t("足場の部材を消す", "Erase Scaffold Parts"))
        layout = QtWidgets.QVBoxLayout(self)
        guide = QtWidgets.QLabel(_t(
            "<b>消したい部材を、続けて2回クリックしてください。</b><br>その部材だけが消えて、数量表からも引かれます。<br>"
            "キーボードの Delete キーは、同じ種類の部材をまとめて消すので、使わないでください。",
            "<b>Double-click the part you want to erase.</b><br>Only that part is removed, and the quantities are updated.<br>"
            "Do not use the Delete key: it removes all parts of the same kind."))
        guide.setWordWrap(True)
        layout.addWidget(guide)
        self.lbl_state = QtWidgets.QLabel(_t("まだ何も消していません。", "Nothing erased yet."))
        self.lbl_state.setWordWrap(True)
        layout.addWidget(self.lbl_state)
        row = QtWidgets.QHBoxLayout()
        layout.addLayout(row)
        self.buttons = []
        for text, work in ((_t("1つ戻す", "Undo one"), self.back), (_t("数量を見る", "Quantities"), self.quantities), (_t("終わる", "Finish"), self.close)):
            button = QtWidgets.QPushButton(text)
            button.setAutoDefault(False)
            button.setStyleSheet("padding: 7px;")
            button.clicked.connect(lambda _checked=False, work=work: work())
            row.addWidget(button)
            self.buttons.append(button)
        self.buttons[0].setEnabled(False)

    # -------- 始まりと終わり
    def start(self):
        global _active
        if _active is not None:
            _active.close()
        view = FreeCADGui.ActiveDocument.ActiveView if FreeCADGui.ActiveDocument else None
        if view is None or not hasattr(view, "addEventCallbackPivy"):
            QtWidgets.QMessageBox.information(None, self.windowTitle(), _t(
                "モデルを表示している画面（3Dビュー）を開いてから、もう一度押してください。",
                "Open the 3D view of the model, then run this tool again."))
            return False
        from pivy import coin
        self.view = view
        kind = coin.SoMouseButtonEvent.getClassTypeId()
        self.calls.append((kind, view.addEventCallbackPivy(kind, self._pressed)))
        _active = self
        FreeCADGui.Selection.clearSelection()
        self.show()
        return True

    def closeEvent(self, event):
        self.stop()
        super(Eraser, self).closeEvent(event)

    def reject(self):                               # Esc キーと、窓を閉じるとき。ここで close を呼ぶと、窓が閉じなくなる
        self.stop()
        super(Eraser, self).reject()

    def stop(self):
        global _active
        for kind, call in self.calls:
            try:
                self.view.removeEventCallbackPivy(kind, call)
            except Exception:                       # 画面が先に閉じられたとき
                pass
        self.calls = []
        if _active is self:
            _active = None

    def _document(self):
        return FreeCAD.listDocuments().get(self.doc)

    def say(self, text, bad=False):
        self.lbl_state.setText(f"<span style='color:{'#b34700' if bad else '#1b6e3c'};'>{text}</span>")

    # -------- マウス
    def _pressed(self, call):
        try:
            from pivy import coin
            event = call.getEvent()
            if event.getButton() != coin.SoMouseButtonEvent.BUTTON1:
                return
            now, spot = time.monotonic(), tuple(event.getPosition().getValue())
            if now < self.quiet:                    # 消した直後に残っているクリックは、数えない
                call.setHandled()
                return
            # 2回目の「押した」が届かない環境もあるので、「押した」と「離した」を別々に数える
            state = event.getState() == coin.SoMouseButtonEvent.DOWN
            before = self.clicks.get(state)
            self.clicks[state] = (now, spot)
            if before is None or now - before[0] > QUICK or math.dist(before[1], spot) > NEAR:
                return
            self.clicks, self.quiet = {}, now + QUICK
            call.setHandled()
            QtCore.QTimer.singleShot(0, lambda: self.pick(spot))        # FreeCAD のクリックの処理が終わってから消す
        except Exception as e:                      # 画面からの呼び出しで失敗しても、FreeCAD を道連れにしない
            FreeCAD.Console.PrintError(f"ScaffoldErase: {e}\n")

    def pick(self, spot):
        """画面の点 spot にある部材を消す"""
        try:
            self._pick(spot)
        except Exception as e:
            FreeCAD.Console.PrintError(f"ScaffoldErase: {e}\n")
            self.say(_t(f"消せませんでした。{e}", f"Could not erase it. {e}"), True)

    def _pick(self, spot):
        doc = self._document()
        if doc is None:
            self.close()
            return
        info = self.view.getObjectInfo((int(spot[0]), int(spot[1])))
        if not info:
            return
        # グループの中の物は、版によって、グループの名前と「中の物.面」の形で返る
        names = [info.get("Object")] + str(info.get("SubName") or "").split(".")[::-1]
        objects = [doc.getObject(n) for n in names if n]
        obj = next((o for o in objects if o is not None and getattr(o, "Shape", None) is not None and scaffold_of(o) is not None), None)
        if obj is None:
            self.say(_t("足場の部材ではありません。", "This is not a scaffold part."), True)
            return
        if hasattr(obj, "ScaffoldNote"):
            self.say(_t("寸法線です。消すときは、選んで Delete キーを押してください。", "This is a dimension. To remove it, select it and press Delete."), True)
            return
        element = str(info.get("Component") or "").split(".")[-1]
        point = FreeCAD.Vector(info["x"], info["y"], info["z"]) if "x" in info else None
        index = piece_at(obj.Shape, element, point)
        if index is None:
            self.say(_t("部材を見分けられませんでした。面の上を、もう一度2回クリックしてください。", "The part could not be identified. Double-click on one of its faces again."), True)
            return
        label = obj.Label
        gui = FreeCADGui.ActiveDocument
        if gui is not None and hasattr(gui, "getInEdit") and gui.getInEdit():
            gui.resetEdit()                         # 2回クリックで、FreeCAD の移動の操作が始まっていたら閉じる
        FreeCADGui.Selection.clearSelection()
        known = erase(obj, index)
        self.erased += 1
        self.buttons[0].setEnabled(True)
        text = _t(f"「{label}」を1つ消しました（合計 {self.erased} 個）。", f"Erased one of \"{label}\" ({self.erased} in total).")
        if not known:
            text += _t("<br>前の版で建てた足場なので、数量は変わりません。", "<br>This scaffold was made with an older version, so the quantities do not change.")
        self.say(text)

    # -------- ボタン
    def back(self):
        doc = self._document()
        if doc is None:
            self.close()
            return
        names = list(getattr(doc, "UndoNames", None) or [])
        if not self.erased or not names or names[0] != STEP:
            self.say(_t("あとから別の操作をしたので、ここからは戻せません。FreeCADの「元に戻す」を使ってください。",
                        "Something else was done after that. Use Undo in FreeCAD instead."), True)
            return
        doc.undo()
        doc.recompute()
        self.erased -= 1
        self.buttons[0].setEnabled(self.erased > 0)
        self.say(_t(f"1つ戻しました（消した部材 {self.erased} 個）。", f"One part restored ({self.erased} erased)."))

    def quantities(self):
        doc = self._document()
        box = doc.getObject(self.box) if doc else None
        if box is not None:
            self.show_list(box, self)

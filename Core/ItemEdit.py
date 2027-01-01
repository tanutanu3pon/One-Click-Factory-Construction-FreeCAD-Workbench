# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/ItemEdit.py
"""選んだ物を、移動・複写・ミラーする。入れ物（Part）は中身ごと、ほかの物の中にある物も、画面の上の位置で動かす"""
import math

import FreeCAD
import FreeCADGui

from Core.Language import tr as _t
from Tool.Construction.ArrayCopy import Item, dress, name_for
from Tool.Convert.ExportJWW import collect_shapes
from Tool.Convert.ExportVR import _place_of


def _kind(obj):
    return getattr(obj, "TypeId", "")


def _holder(obj):
    """Body の中の部品を選んだときは、Body"""
    return next((p for p in getattr(obj, "InList", []) if _kind(p).startswith("PartDesign::Body")), obj)


def chosen():
    """選んだ物のうち、いちばん外側の物の一覧。位置を持たないグループは、中身に置きかえる"""
    out = []

    def _add(obj, depth=0):
        if _kind(obj).startswith("App::DocumentObjectGroup") and depth < 10:
            for child in list(obj.Group):
                _add(child, depth + 1)
        elif hasattr(obj, "Placement") and obj not in out:
            out.append(obj)
    for obj in FreeCADGui.Selection.getSelection():
        _add(_holder(obj))
    inner = set()

    def _inside(obj, depth=0):
        for child in getattr(obj, "Group", None) or ():
            inner.add(child.Name)
            if depth < 10:
                _inside(child, depth + 1)
    for obj in out:
        _inside(obj)
    return [o for o in out if o.Name not in inner and collect_shapes([o])]


class Root:
    """選んだ物1つと、その中の形のある物"""
    def __init__(self, obj):
        self.obj = obj
        self.items = [Item(o) for o in collect_shapes([obj])]
        self.box = getattr(obj, "Group", None) is not None and not _kind(obj).startswith("PartDesign::Body")
        self.runs = [r for i in self.items for r in i.runs]


def _parent(obj):
    """親の入れ物の位置"""
    return _place_of(obj).multiply(obj.Placement.inverse())


def move(root, step):
    """その場で動かす。戻り値: 動いたか（ほかの物に固定されていると、動かない）"""
    obj = root.obj
    parent, goal = _parent(obj), FreeCAD.Placement(step, FreeCAD.Rotation()).multiply(_place_of(obj))
    obj.Placement = parent.inverse().multiply(goal)
    obj.Document.recompute()
    return (_place_of(obj).Base - goal.Base).Length < 1e-4 + 1e-9 * goal.Base.Length


def _home(obj):
    return next((p for p in getattr(obj, "InList", []) if _kind(p).startswith("App::DocumentObjectGroup")), None)


def _gather(doc, root, made, tail):
    """複写した物に名前を付け、元と同じように入れ物やグループへ入れる"""
    top = made[0]
    if root.box:
        top = doc.addObject("App::Part", "Copy")
        for obj in made:
            top.addObject(obj)
    top.Label = root.obj.Label + tail
    home = _home(root.obj)
    if home is not None:
        home.addObject(top)
    return top


def _new(doc, item, mesh):
    obj = doc.addObject("Mesh::Feature" if mesh else "Part::Feature", name_for(item.obj, "Copy"))
    obj.Label = item.obj.Label
    return obj


def copy(doc, root, step):
    shift, made = FreeCAD.Placement(step, FreeCAD.Rotation()), []
    for item in root.items:
        obj = _new(doc, item, item.mesh)
        if item.mesh:
            obj.Mesh = item.obj.Mesh.copy()
        else:
            obj.Shape = item.obj.Shape.copy()
        obj.Placement = shift.multiply(item.place)
        dress(obj, item.obj)
        made.append(obj)
    return _gather(doc, root, made, _t("（コピー）", " (copy)"))


# ---------------------------------------------------------------- ミラー
def flip(p, a, b):
    """点 p を、a と b を通る線で折り返した点"""
    ux, uy = b[0] - a[0], b[1] - a[1]
    k = 2 * ((p[0] - a[0]) * ux + (p[1] - a[1]) * uy) / (ux * ux + uy * uy)
    return 2 * a[0] + k * ux - p[0], 2 * a[1] + k * uy - p[1]


def _matrix(a, b):
    turn = 2 * math.atan2(b[1] - a[1], b[0] - a[0])
    c, s = math.cos(turn), math.sin(turn)
    x, y = a[0] - c * a[0] - s * a[1], a[1] - s * a[0] + c * a[1]
    return FreeCAD.Matrix(c, s, 0, x, s, -c, 0, y, 0, 0, 1, 0, 0, 0, 0, 1)


def is_words(obj):
    """吹き出しの文字。裏返すと読めなくなる"""
    return obj.Name.startswith("Callout_Text")


def _mirrored(item, a, b):
    """折り返した形（画面全体の座標）"""
    if item.mesh:
        mesh = item.obj.Mesh.copy()
        mesh.Placement = FreeCAD.Placement()
        mesh.transform(_matrix(a, b).multiply(item.place.toMatrix()))
        mesh.flipNormals()                           # 折り返すと、面の裏と表が入れかわる
        return mesh
    shape = item.obj.Shape.copy()
    shape.Placement = item.place
    if is_words(item.obj):                           # 文字は裏返さず、折り返した所へ動かす
        box = item.box
        mid = ((box.XMin + box.XMax) / 2, (box.YMin + box.YMax) / 2)
        to = flip(mid, a, b)
        shape.translate(FreeCAD.Vector(to[0] - mid[0], to[1] - mid[1], 0))
        return shape
    size = math.dist(a, b)
    return shape.mirror(FreeCAD.Vector(a[0], a[1], 0), FreeCAD.Vector(-(b[1] - a[1]) / size, (b[0] - a[0]) / size, 0))


def mirror(doc, root, a, b, keep):
    """折り返す。keep でなければ、ふつうの形はその場で書きかえ、履歴のある物は隠して写しを置く"""
    plain = all(_kind(i.obj) in ("Part::Feature", "Mesh::Feature") for i in root.items)
    shapes = [_mirrored(i, a, b) for i in root.items]
    if plain and not keep:
        for item, shape in zip(root.items, shapes):
            back = _parent(item.obj).inverse()
            if item.mesh:
                shape.transform(back.toMatrix())
                item.obj.Mesh = shape
                item.obj.Placement = FreeCAD.Placement()
            else:
                shape.Placement = back.multiply(shape.Placement)
                item.obj.Shape = shape
        return root.obj
    made = []
    for item, shape in zip(root.items, shapes):
        obj = _new(doc, item, item.mesh)
        if item.mesh:
            obj.Mesh = shape
        else:
            obj.Shape = shape
        dress(obj, item.obj)
        made.append(obj)
    top = _gather(doc, root, made, _t("（ミラー）", " (mirrored)"))
    if not keep:
        root.obj.ViewObject.Visibility = False
    return top

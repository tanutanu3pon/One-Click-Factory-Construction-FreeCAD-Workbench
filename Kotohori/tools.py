# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
"""道具の中身。FreeCADのPartの機能で形を作る。1回の操作は「元に戻す」1回で取り消せる。"""
import base64
import json
import os
import re
import tempfile

import FreeCAD
import Part

from . import toolspec
from .lang import base, tr
from .toolspec import ToolError

V = FreeCAD.Vector
MARK = "MadeByAI"
STEP = "KotohoriStep"           # 寸法が形に残らない道具の、頼まれた内容
KINDS = {   # 種類: (FreeCADの型, {AI側の名前: FreeCAD側の名前})
    "box": ("Part::Box", {"length": "Length", "width": "Width", "height": "Height"}),
    "cylinder": ("Part::Cylinder", {"radius": "Radius", "height": "Height"}),
    "cone": ("Part::Cone", {"radius": "Radius1", "radius2": "Radius2", "height": "Height"}),
    "sphere": ("Part::Sphere", {"radius": "Radius"}),
    "torus": ("Part::Torus", {"radius": "Radius1", "radius2": "Radius2"}),
    "prism": ("Part::Prism", {"sides": "Polygon", "radius": "Circumradius", "height": "Height"}),
}
SIZE_NAMES = ("length", "width", "height", "radius", "radius2", "sides")


def _r(x):
    return round(float(x), 3)


def _gui():
    if not FreeCAD.GuiUp:
        return None
    import FreeCADGui
    return FreeCADGui


def _doc(create=False):
    doc = FreeCAD.ActiveDocument
    if doc is None:
        if not create:
            raise ToolError(base("開いているドキュメントがありません。", "No document is open."))
        doc = FreeCAD.newDocument("AI_Model")
    doc.UndoMode = 1
    return doc


def _find(doc, key):
    obj = doc.getObject(key) if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) else None
    if obj is None:
        same = [o for o in doc.Objects if o.Label == key]
        if len(same) > 1:
            raise ToolError(base(f"「{key}」が複数あります。list_objects の name で指定してください。",
                f"More than one object is called \"{key}\". Use its name from list_objects."))
        obj = same[0] if same else None
    if obj is None:
        raise ToolError(base(f"「{key}」が見つかりません。list_objects で名前を確かめてください。",
            f"\"{key}\" was not found. Check the names with list_objects."))
    return obj


def _solid(doc, key):
    obj = _find(doc, key)
    shape = getattr(obj, "Shape", None)
    if shape is None or shape.isNull() or not shape.Solids:
        raise ToolError(base(f"「{key}」は立体ではありません。", f"\"{key}\" is not a solid."))
    return obj


def _visible(obj, on):
    view = getattr(obj, "ViewObject", None)
    if view is not None:
        view.Visibility = on


def _add(doc, type_id, name, args, default):
    obj = doc.addObject(type_id, name)
    obj.Label = args.get("label", default)
    obj.addProperty("App::PropertyBool", MARK, "AI", tr("AI連携で作成", "Made by AI"))
    setattr(obj, MARK, True)
    obj.setEditorMode(MARK, 1)
    return obj


def _remember(obj, a, names):
    """ボタンにするときに使えるよう、頼まれた内容を立体に付けておく（ファイルに保存しても残る）"""
    obj.addProperty("App::PropertyString", STEP, "AI", tr("KOTOHORIの作り方", "How KOTOHORI made it"))
    setattr(obj, STEP, json.dumps({k: a[k] for k in names if k in a}, ensure_ascii=False))
    obj.setEditorMode(STEP, 2)


def memory(obj):
    try:
        data = json.loads(getattr(obj, STEP, "") or "{}")
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def _place(args, old=None):
    base = V(*args["position"]) if "position" in args else (old.Base if old else V(0, 0, 0))
    if "rotation" in args:
        x, y, z = args["rotation"]
        rot = FreeCAD.Rotation(z, y, x)
    else:
        rot = old.Rotation if old else FreeCAD.Rotation()
    return FreeCAD.Placement(base, rot)


def _broken(doc):
    """計算に失敗している物の名前"""
    bad = set()
    for o in doc.Objects:
        if "Invalid" in getattr(o, "State", []):
            bad.add(o.Name)
    return bad


def _finish(doc, obj, before):
    """再計算して、形が正しくできたことを確かめる"""
    doc.recompute()
    new = _broken(doc) - before
    if new:
        names = base("、", ", ").join(doc.getObject(n).Label for n in sorted(new))
        raise ToolError(base(f"この寸法では形を作れませんでした（{names}）。", f"The shape could not be built with these sizes ({names})."))
    if obj is not None:
        s = obj.Shape
        if s.isNull() or not s.Solids or s.Volume < 1e-6:
            raise ToolError(base("立体が残りませんでした。位置と大きさを見直してください。", "No solid was left. Check the position and size."))
        if not s.isValid():
            raise ToolError(base("形に破れや重なりができました。寸法を少し変えてください。", "The shape has gaps or overlaps. Change the sizes slightly."))


def _half(obj):
    """箱の角から、底面の中心までのずれ。箱以外は初めから中心なので0"""
    if obj.TypeId != "Part::Box":
        return V(0, 0, 0)
    return V(float(obj.Length) / 2, float(obj.Width) / 2, 0)


def _center(obj):
    """AIとのやり取りで使う位置。箱も円柱と同じように、底面の中心で表す"""
    return obj.Placement.Base + obj.Placement.Rotation.multVec(_half(obj))


def _put(obj, center, rot):
    half = _half(obj)
    obj.Placement = FreeCAD.Placement(center + rot.multVec(V(-half.x, -half.y, 0)), rot)


def _use_diameter(kind, a):
    """直径で渡されたら半径に直す"""
    if "diameter" in a:
        if kind not in ("cylinder", "sphere"):
            raise ToolError(base("diameter が使えるのは cylinder と sphere だけです。", "diameter works only for cylinder and sphere."))
        if "radius" in a:
            raise ToolError(base("radius と diameter は、どちらか1つだけにしてください。", "Give either radius or diameter, not both."))
        a["radius"] = a.pop("diameter") / 2


def _info(obj):
    d = {"name": obj.Name, "label": obj.Label, "type": obj.TypeId}
    for kind, (type_id, props) in KINDS.items():
        if obj.TypeId == type_id:
            d["kind"] = kind
            d["sizes"] = {a: _r(getattr(obj, b)) for a, b in props.items()}
    place = getattr(obj, "Placement", None)
    if place is not None:
        c = _center(obj)
        d["position"] = [_r(c.x), _r(c.y), _r(c.z)]
    s = getattr(obj, "Shape", None)
    if s is not None and not s.isNull():
        b = s.BoundBox
        d["volume_mm3"] = _r(s.Volume)
        d["bounds"] = {"min": [_r(b.XMin), _r(b.YMin), _r(b.ZMin)], "max": [_r(b.XMax), _r(b.YMax), _r(b.ZMax)],
                       "size": [_r(b.XLength), _r(b.YLength), _r(b.ZLength)]}
    view = getattr(obj, "ViewObject", None)
    if view is not None:
        d["visible"] = bool(view.Visibility)
    return d


# ---------------------------------------------------------------- 形を作る道具
def create_primitive(doc, a):
    type_id, props = KINDS[a["kind"]]
    _use_diameter(a["kind"], a)
    given = {k for k in SIZE_NAMES if k in a}
    if given != set(props):
        raise ToolError(base(f"{a['kind']} に必要な寸法は {'、'.join(props)} です。",
            f"{a['kind']} needs these sizes: {', '.join(props)}."))
    if a["kind"] == "torus" and not 0 < a["radius2"] < a["radius"]:
        raise ToolError(base("トーラスの radius2（太さの半径）は、0より大きく radius より小さくしてください。",
            "radius2 of a torus (tube radius) must be greater than 0 and smaller than radius."))
    if a["kind"] == "cone" and abs(a["radius"] - a["radius2"]) < 1e-6:
        raise ToolError(base("上下の半径が同じときは cylinder を使ってください。", "Use cylinder when both radii are the same."))
    obj = _add(doc, type_id, "AI_" + a["kind"], a, a["kind"])
    for k, prop in props.items():
        setattr(obj, prop, a[k])
    place = _place(a)
    _put(obj, place.Base, place.Rotation)
    return obj


def _face(points):
    pts = [p for i, p in enumerate(points) if i == 0 or p.distanceToPoint(points[i - 1]) > 1e-6]
    if len(pts) > 1 and pts[0].distanceToPoint(pts[-1]) <= 1e-6:
        pts.pop()
    if len(pts) < 3:
        raise ToolError(base("輪郭には、異なる点が3つ以上必要です。", "An outline needs at least 3 different points."))
    face = Part.Face(Part.makePolygon(pts + [pts[0]]))
    if not face.isValid() or face.Area < 1e-6:
        raise ToolError(base("輪郭が交差しているか、つぶれています。点の順番を見直してください。",
            "The outline crosses itself or is flat. Check the order of the points."))
    return face


def _feature(doc, shape, name, a, default):
    if shape.Volume < 0:
        shape.reverse()
    obj = _add(doc, "Part::Feature", name, a, default)
    obj.Shape = shape
    obj.Placement = _place(a)
    return obj


def create_extrusion(doc, a):
    face = _face([V(x, y, 0) for x, y in a["points"]])
    obj = _feature(doc, face.extrude(V(0, 0, a["height"])), "AI_extrusion", a, tr("押し出し", "Extrusion"))
    _remember(obj, a, ("points", "height"))
    return obj


def create_revolution(doc, a):
    if any(r < 0 for r, _ in a["points"]):
        raise ToolError(base("断面の半径は0以上にしてください。", "Profile radius must be 0 or more."))
    face = _face([V(r, 0, z) for r, z in a["points"]])
    obj = _feature(doc, face.revolve(V(0, 0, 0), V(0, 0, 1), 360), "AI_revolution", a, tr("回転体", "Revolution"))
    _remember(obj, a, ("points",))
    return obj


def combine(doc, a):
    base = _solid(doc, a["base"])
    tools = [_solid(doc, t) for t in a["tools"]]
    if len({o.Name for o in [base] + tools}) != len(tools) + 1:
        raise ToolError(base("同じ立体が2回指定されています。", "The same solid is listed twice."))
    op = a["operation"]
    if op == "cut":
        tool = tools[0]
        if len(tools) > 1:
            tool = _add(doc, "Part::MultiFuse", "AI_tools", {}, tr("切り取る形", "Cutting shape"))
            tool.Shapes = tools
        obj = _add(doc, "Part::Cut", "AI_cut", a, tr("切り取り", "Cut"))
        obj.Base, obj.Tool = base, tool
        _visible(tool, False)
    else:
        type_id = "Part::MultiFuse" if op == "fuse" else "Part::MultiCommon"
        obj = _add(doc, type_id, "AI_" + op, a, tr("合体", "Joined") if op == "fuse" else tr("重なり", "Overlap"))
        obj.Shapes = [base] + tools
    for o in [base] + tools:
        _visible(o, False)
    return obj


def _copies(shape, a):
    cx, cy = a.get("center", [0, 0])
    copies = []
    for i in range(int(a["count"])):
        s = shape.copy()
        if a["mode"] == "circular":
            s.rotate(V(cx, cy, 0), V(0, 0, 1), 360.0 * i / a["count"])
        else:
            s.translate(V(*a["step"]) * i)
        copies.append(s)
    return Part.makeCompound(copies)


def repeat(doc, a):
    src = _solid(doc, a["object"])
    if a["mode"] == "linear" and V(*a.get("step", [0, 0, 0])).Length < 1e-6:
        raise ToolError(base("linear では step（間隔）を指定してください。", "linear needs step (the spacing)."))
    obj = _add(doc, "Part::Feature", "AI_repeat", a, tr("並べた形", "Pattern"))
    obj.Shape = _copies(src.Shape, a)
    _remember(obj, dict(a, object=src.Name), ("object", "mode", "count", "center", "step"))
    _visible(src, False)
    return obj


def _refresh_repeats(doc):
    """元の立体の寸法を変えたとき、並べた形も作り直す"""
    doc.recompute()
    for o in doc.Objects:
        a = memory(o)
        if o.TypeId == "Part::Feature" and "mode" in a:
            src = doc.getObject(a["object"])
            if src is not None:
                place = o.Placement
                o.Shape = _copies(src.Shape, a)
                o.Placement = place
                doc.recompute()


def _seams(shape):
    """円柱の側面の継ぎ目など、角ではない縁（1つの面の輪郭に2回出てくる）"""
    found = []
    for f in shape.Faces:
        for w in f.Wires:
            seen = []
            for e in w.Edges:
                if any(e.isSame(x) for x in seen):
                    found.append(e)
                seen.append(e)
    return found


def _edges(shape):
    """(番号, 縁)。丸められない縁は除く"""
    seams, out = _seams(shape), []
    for i, e in enumerate(shape.Edges, 1):
        if e.Length > 1e-6 and not getattr(e, "Degenerated", False) and not any(e.isSame(x) for x in seams):
            out.append((i, e))
    return out


def round_edges(doc, a):
    src = _solid(doc, a["object"])
    if ("edges" in a) == ("edge_numbers" in a):
        raise ToolError(base("edges か edge_numbers の、どちらか1つを指定してください。", "Give either edges or edge_numbers, not both."))
    box, usable = src.Shape.BoundBox, _edges(src.Shape)
    if "edge_numbers" in a:
        numbers = sorted(set(a["edge_numbers"]))
        wrong = set(numbers) - {i for i, _ in usable}
        if wrong:
            raise ToolError(base(f"丸められない縁の番号です: {sorted(wrong)}", f"These edges cannot be rounded: {sorted(wrong)}"))
    else:
        def match(e):
            b = e.BoundBox
            if a["edges"] == "top":
                return b.ZMin > box.ZMax - 1e-4
            if a["edges"] == "bottom":
                return b.ZMax < box.ZMin + 1e-4
            if a["edges"] == "vertical":
                return b.ZLength > 1e-4 and b.XLength < 1e-4 and b.YLength < 1e-4
            return True
        numbers = [i for i, e in usable if match(e)]
    if not numbers:
        raise ToolError(base("当てはまる縁がありません。check_model で縁の番号を確かめてください。",
            "No matching edges. Find edge numbers with check_model."))
    fillet = a["style"] == "fillet"
    obj = _add(doc, "Part::Fillet" if fillet else "Part::Chamfer", "AI_" + a["style"], a,
               tr("丸め", "Rounded") if fillet else tr("面取り", "Beveled"))
    obj.Base = src
    obj.Edges = [(i, a["size"], a["size"]) for i in numbers]
    _remember(obj, a, ("edges",))
    _visible(src, False)
    return obj


def adjust_solid(doc, a):
    obj = _find(doc, a["object"])
    _use_diameter(next((k for k, v in KINDS.items() if v[0] == obj.TypeId), ""), a)
    center = _center(obj) if hasattr(obj, "Placement") else None
    sizes = {k: a[k] for k in SIZE_NAMES if k in a}
    if sizes:
        props = next((p for t, p in KINDS.values() if t == obj.TypeId), None)
        if props is None:
            raise ToolError(base("この立体の寸法は直接変えられません。元になった立体を変えるか、作り直してください。",
                "The size of this solid cannot be changed directly. Change the solid it was made from, or rebuild it."))
        wrong = set(sizes) - set(props)
        if wrong:
            raise ToolError(base(f"この立体で変えられる寸法は {'、'.join(props)} です。",
                f"Sizes you can change on this solid: {', '.join(props)}."))
        for k, v in sizes.items():
            setattr(obj, props[k], v)
    if "position" in a or "rotation" in a or (sizes and obj.TypeId == "Part::Box"):
        place = _place(a, obj.Placement)          # 位置を渡されなければ、中心を動かさない
        _put(obj, V(*a["position"]) if "position" in a else center, place.Rotation)
    if "label" in a:
        obj.Label = a["label"]
    return obj


def remove_solid(doc, a):
    obj = _find(doc, a["object"])
    if not getattr(obj, MARK, False):
        raise ToolError(base("利用者が作った物は、AIからは消せません。", "The AI cannot delete things the user made."))
    users = [o.Label for o in obj.InList]
    if users:
        raise ToolError(base(f"「{'、'.join(users)}」に使われているため消せません。",
            f"It cannot be deleted because it is used by: {', '.join(users)}."))
    children = list(obj.OutList)
    doc.removeObject(obj.Name)
    for c in children:
        _visible(c, True)
    return None


# ---------------------------------------------------------------- 見る・書き出す道具
def list_objects(doc, a):
    objs = [_info(o) for o in doc.Objects if hasattr(o, "Shape")]
    return {"document": doc.Label, "count": len(objs), "objects": objs[:200]}


def check_model(doc, a):
    obj = _solid(doc, a["object"])
    s, notes = obj.Shape, []
    if not s.isValid():
        notes.append(base("形に破れや重なりがあります。", "The shape has gaps or overlaps."))
    if len(s.Solids) > 1:
        notes.append(base(f"立体が {len(s.Solids)} 個に分かれています。1つにするなら combine の fuse を使います。",
            f"There are {len(s.Solids)} separate solids. Use fuse in combine to join them."))
    if any(not x.isClosed() for x in s.Shells):
        notes.append(base("閉じていない面があります。", "Some surfaces are not closed."))
    if abs(s.BoundBox.ZMin) > 0.001:
        notes.append(base(f"底面が Z={_r(s.BoundBox.ZMin)} にあります。造形時はスライスソフトで台に置いてください。",
            f"The bottom is at Z={_r(s.BoundBox.ZMin)}. Place it on the bed in your slicer before printing."))
    edges = [{"number": i, "length": _r(e.Length),
              "center": [_r(e.BoundBox.Center.x), _r(e.BoundBox.Center.y), _r(e.BoundBox.Center.z)],
              "size": [_r(e.BoundBox.XLength), _r(e.BoundBox.YLength), _r(e.BoundBox.ZLength)]}
             for i, e in _edges(s)]
    return dict(_info(obj), solids=len(s.Solids), notes=notes or [base("問題は見つかりませんでした。", "No problems found.")],
                edge_count=len(edges), edges=edges[:150])


def look_at_model(doc, a):
    gui = _gui()
    view = gui.getDocument(doc.Name).ActiveView if gui else None
    if view is None or not hasattr(view, "saveImage"):
        raise ToolError(base("3Dビューが開いていません。", "The 3D view is not open."))
    direction = a.get("direction", "isometric")
    getattr(view, "view" + direction.capitalize())()
    view.fitAll()
    gui.updateGui()
    fd, path = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    try:
        view.saveImage(path, 900, 700, "White")
        with open(path, "rb") as f:
            data = f.read()
    finally:
        os.remove(path)
    if not data:
        raise ToolError(base("画像を作れませんでした。", "The image could not be made."))
    return {"direction": direction, "image_png": base64.b64encode(data).decode("ascii")}


def export_folder():
    from .qt import QtCore
    place = getattr(QtCore.QStandardPaths, "StandardLocation", QtCore.QStandardPaths).DocumentsLocation
    root = QtCore.QStandardPaths.writableLocation(place) or os.path.expanduser("~")
    return os.path.join(root, "KOTOHORI")


def _free_path(folder, name, ext):
    name = name.strip(" .")
    if not re.fullmatch(r"[\w\- ().]+", name) or re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name):
        raise ToolError(base("ファイル名には、文字、数字、-、_ だけを使ってください。", "Use only letters, numbers, - and _ in the file name."))
    path, n = os.path.join(folder, f"{name}.{ext}"), 2
    while os.path.exists(path):
        path, n = os.path.join(folder, f"{name}_{n}.{ext}"), n + 1
    return path


def export_model(doc, a):
    fmt = a["format"]
    obj = None
    if fmt != "fcstd":
        if "object" not in a:
            raise ToolError(base("書き出す立体を object で指定してください。", "Choose the solid to export with object."))
        obj = _solid(doc, a["object"])
    folder = export_folder()
    os.makedirs(folder, exist_ok=True)
    path = _free_path(folder, a["file_name"], {"stl": "stl", "step": "step", "fcstd": "FCStd"}[fmt])
    if fmt == "stl":
        import MeshPart
        MeshPart.meshFromShape(Shape=obj.Shape, LinearDeflection=0.05, AngularDeflection=0.35,
                               Relative=False).write(path)
    elif fmt == "step":
        obj.Shape.exportStep(path)
    else:
        doc.saveCopy(path)
    if not os.path.isfile(path):
        raise ToolError(base("ファイルを書き出せませんでした。", "The file could not be written."))
    return {"saved": path, "bytes": os.path.getsize(path)}


def undo(doc, a):
    names = list(getattr(doc, "UndoNames", []))
    if not names or not names[0].startswith("KOTOHORI: "):
        raise ToolError(base("直前の操作はAIのものではないため、取り消しませんでした。",
            "The last action was not done by the AI, so it was not undone."))
    doc.undo()
    doc.recompute()
    return {"undone": names[0].split(": ", 1)[1]}


def save_as_button(doc, a):
    from . import recipe
    return recipe.save_from_ai(doc, a)


def press_button(doc, a):
    from . import recipe, store
    data = recipe.load(a["name"])
    return _info(recipe.press(doc, data, dict(store.set_values(data, a["set"]) if "set" in a else {}, **a.get("values", {}))))


def resize_button_solid(doc, a):
    from . import recipe
    return _info(recipe.resize(doc, _solid(doc, a["object"]), a["values"]))


def list_buttons(_doc_unused, a):
    from . import recipe
    out = []
    for r in recipe.load_all()[0]:
        one = {"name": r["name"], "inputs": {i["name"]: i["default"] for i in r["inputs"]}}
        one.update({k: r[k] for k in ("group", "note") if k in r})
        if r.get("sets"):
            one["sets"] = {s["name"]: s["values"] for s in r["sets"]}
        out.append(one)
    return {"buttons": out}


MAKERS = {f.__name__: f for f in (create_primitive, create_extrusion, create_revolution, combine, repeat,
                                  round_edges, adjust_solid, remove_solid)}
READERS = {f.__name__: f for f in (list_objects, check_model, look_at_model, export_model, undo,
                                   save_as_button, press_button, resize_button_solid, list_buttons)}
CREATE = ("create_primitive", "create_extrusion", "create_revolution")


def _make(name, args):
    doc = _doc(create=name in CREATE)
    before = _broken(doc)
    volume = None
    doc.openTransaction("KOTOHORI: " + toolspec.BY_NAME[name]["title"])
    try:
        if name == "combine":
            volume = _solid(doc, args["base"]).Shape.Volume
        obj = MAKERS[name](doc, args)
        if name == "adjust_solid":
            _refresh_repeats(doc)
        _finish(doc, obj if obj is not None and hasattr(obj, "Shape") else None, before)
        doc.commitTransaction()
    except Exception:
        doc.abortTransaction()
        doc.recompute()
        raise
    result = _info(obj) if obj is not None else {"deleted": args["object"]}
    if name == "combine" and args["operation"] == "cut" and abs(volume - obj.Shape.Volume) < 1e-6:
        result["warning"] = base("切り取っても体積が変わっていません。相手の立体が重なっていない可能性があります。",
            "The volume did not change after cutting. The solids may not overlap.")
    elif name == "combine" and args["operation"] == "cut":
        b = _find(doc, args["base"]).Shape.BoundBox
        for t in args["tools"]:
            c = _find(doc, t).Shape.BoundBox
            if c.XMin < b.XMin - 1e-6 or c.YMin < b.YMin - 1e-6 or c.XMax > b.XMax + 1e-6 or c.YMax > b.YMax + 1e-6:
                result["warning"] = base(f"「{t}」が「{args['base']}」の横へはみ出しています。穴のつもりなら位置が違います。",
                    f"\"{t}\" sticks out of the side of \"{args['base']}\". If it is meant to be a hole, its position is wrong.")
    gui = _gui()
    if gui is not None:
        view = gui.getDocument(doc.Name).ActiveView
        if hasattr(view, "fitAll") and len(doc.Objects) == 1:
            view.viewIsometric()
            view.fitAll()
    return result


def run(name, args):
    """受付から呼ばれる入口。何をしたかをレポートビューに残す"""
    try:
        args = toolspec.validate(name, args)
        result = _make(name, args) if name in MAKERS else READERS[name](
            None if name == "list_buttons" else _doc(create=name == "press_button"), args)
        FreeCAD.Console.PrintMessage(tr(f"[KOTOHORI] {toolspec.BY_NAME[name]['title']}: 完了\n",
            f"[KOTOHORI] {toolspec.BY_NAME[name]['title']}: done\n"))
        return {"ok": True, "result": result}
    except ToolError as e:
        message = str(e)
    except Exception as e:
        message = base(f"FreeCADで作れませんでした（{type(e).__name__}: {e}）。寸法や位置を変えてみてください。",
            f"FreeCAD could not build it ({type(e).__name__}: {e}). Try other sizes or positions.")
    FreeCAD.Console.PrintWarning(f"[KOTOHORI] {name}: {message}\n")
    return {"ok": False, "error": message}

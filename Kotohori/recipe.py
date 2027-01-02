# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
"""
会話で作った物を「ボタン」にする。
できた立体から作り方を読み取り、寸法を変えて作り直せる形（レシピ）で保存する。
レシピは値と式だけのファイルで、プログラムは入らない。人からもらったファイルも、毎回すべて検査する。
"""
import ast
import json
import keyword
import math
import os
import re
import unicodedata

import FreeCAD
import Part

from . import toolspec, tools
from .lang import base
from .toolspec import ToolError

FORMAT = 1
OPS = ("create_primitive", "create_extrusion", "create_revolution", "combine", "repeat", "round_edges", "adjust_solid")
MAX_STEPS, MAX_BYTES, MAX_IMAGE = 500, 20_000_000, 400_000
MAX_GROUP, MAX_NOTE, MAX_SETS = 30, 300, 50
MADE, MAX_MADE = "KotohoriButton", 1_000_000        # できた物に付けておく、ボタンの内容と寸法
WHOLE = ("count", "sides")
JA = {"length": base("横幅", "Length"), "width": base("奥行", "Width"), "height": base("高さ", "Height"), "radius": base("半径", "Radius"), "radius2": base("上の半径", "Top_radius"),
      "diameter": base("直径", "Diameter"), "sides": base("角の数", "Sides"), "count": base("個数", "Count"), "size": base("丸めの大きさ", "Edge_size")}


# ---------------------------------------------------------------- 式
def clean_name(text):
    """式の中で使える名前に整える"""
    s = re.sub(r"\W+", "_", unicodedata.normalize("NFKC", str(text))).strip("_")[:30]
    if s and s[0].isdigit():
        s = "_" + s
    if not s.isidentifier() or keyword.iskeyword(s) or s in ("min", "max"):
        raise ToolError(base(f"「{text}」は寸法の名前に使えません。文字で始まる短い名前にしてください。",
            f"\"{text}\" cannot be used as a size name. Use a short name that starts with a letter."))
    return s


def calc(formula, values):
    """足し算・引き算・掛け算・割り算と min・max だけの計算。ほかの命令はすべて断る"""
    bad = ToolError(base(f"式「{str(formula)[:60]}」を計算できません。使えるのは + - * / ( ) min max と、寸法の名前だけです。",
        f"The formula \"{str(formula)[:60]}\" cannot be calculated. Use only + - * / ( ) min max and size names."))
    if not isinstance(formula, str) or len(formula) > 200:
        raise bad

    def go(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return float(n.value)
        if isinstance(n, ast.Name) and n.id in values:
            return float(values[n.id])
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            return -go(n.operand) if isinstance(n.op, ast.USub) else go(n.operand)
        if isinstance(n, ast.BinOp):
            a, b = go(n.left), go(n.right)
            if isinstance(n.op, ast.Add):
                return a + b
            if isinstance(n.op, ast.Sub):
                return a - b
            if isinstance(n.op, ast.Mult):
                return a * b
            if isinstance(n.op, ast.Div) and b != 0:
                return a / b
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("min", "max") \
                and not n.keywords and 1 <= len(n.args) <= 10:
            return (min if n.func.id == "min" else max)([go(x) for x in n.args])
        raise bad

    try:
        result = go(ast.parse(formula.strip(), mode="eval").body)
    except (SyntaxError, ValueError, RecursionError, MemoryError, OverflowError):
        raise bad
    if not math.isfinite(result):
        raise bad
    return result


# ---------------------------------------------------------------- 1つの値を読む・書く
def _slot(args, field):
    if field.startswith(("position_", "step_")):
        key, axis = field.rsplit("_", 1)
        if key not in args:
            return None, None
        return args[key], "xyz".index(axis)
    return (args, field) if field in args else (None, None)


def get_field(step, field):
    box, key = _slot(step["args"], field)
    return None if box is None else box[key]


def set_field(step, field, value):
    box, key = _slot(step["args"], field)
    box[key] = value


# ---------------------------------------------------------------- できた立体から作り方を読み取る
def _n(x):
    x = round(float(x), 6)
    return int(x) if x == int(x) else x


def _angles(rot):
    z, y, x = rot.toEuler()
    return [_n(x), _n(y), _n(z)]


def extract(doc, obj):
    """(手順の一覧, FreeCADの名前→手順の番号)。前の立体から順に並ぶ"""
    steps, ids, open_now = [], {}, set()

    def add(op, args):
        if len(steps) >= MAX_STEPS:
            raise ToolError(base(f"手順が多すぎます（{MAX_STEPS}まで）。", f"Too many steps (up to {MAX_STEPS})."))
        steps.append({"id": f"s{len(steps) + 1}", "op": op, "args": args})
        return steps[-1]["id"]

    def spot(o, args, point=None):
        c = point or o.Placement.Base
        args["position"] = [_n(c.x), _n(c.y), _n(c.z)]
        turn = _angles(o.Placement.Rotation)
        if any(turn):
            args["rotation"] = turn
        return args

    def fixed(o):
        """作り方が分からない立体は、形をそのまま持っておく。寸法は変えられない"""
        return add("fixed", {"label": o.Label, "brep": o.Shape.exportBrepToString()})

    def visit(o):
        if o.Name in ids:
            return ids[o.Name]
        if o.Name in open_now or getattr(o, "Shape", None) is None or o.Shape.isNull() or not o.Shape.Solids:
            raise ToolError(base(f"「{o.Label}」は立体ではないため、ボタンにできません。",
                f"\"{o.Label}\" is not a solid, so it cannot become a button."))
        open_now.add(o.Name)
        mem, kind = tools.memory(o), next((k for k, v in tools.KINDS.items() if v[0] == o.TypeId), None)
        label, moved = {"label": o.Label}, False
        if kind:
            args = dict(label, kind=kind, **{a: _n(getattr(o, p)) for a, p in tools.KINDS[kind][1].items()})
            if kind in ("cylinder", "sphere"):
                args["diameter"] = _n(args.pop("radius") * 2)
            sid = add("create_primitive", spot(o, args, tools._center(o)))
        elif o.TypeId in ("Part::Cut", "Part::Fuse", "Part::Common"):
            body, tool = visit(o.Base), visit(o.Tool)
            sid = add("combine", dict(label, operation=o.TypeId[6:].lower(), base=body, tools=[tool]))
            moved = True
        elif o.TypeId in ("Part::MultiFuse", "Part::MultiCommon"):
            parts = [visit(x) for x in o.Shapes]
            op = "fuse" if o.TypeId == "Part::MultiFuse" else "common"
            sid = add("combine", dict(label, operation=op, base=parts[0], tools=parts[1:]))
            moved = True
        elif o.TypeId in ("Part::Fillet", "Part::Chamfer") and len({_n(r) for e in o.Edges for r in e[1:3]}) == 1:
            args = dict(label, object=visit(o.Base), style=o.TypeId[6:].lower(), size=_n(o.Edges[0][1]))
            if mem.get("edges"):
                args["edges"] = mem["edges"]
            else:
                args["edge_numbers"] = [int(e[0]) for e in o.Edges]
            sid = add("round_edges", args)
            moved = True
        elif o.TypeId == "Part::Feature" and "points" in mem:
            op = "create_extrusion" if "height" in mem else "create_revolution"
            sid = add(op, spot(o, dict(label, **mem)))
        elif o.TypeId == "Part::Feature" and "mode" in mem and doc.getObject(mem["object"]) is not None:
            args = dict(label, **mem)
            args["object"] = visit(doc.getObject(mem["object"]))
            sid = add("repeat", args)
            moved = True
        else:
            sid = fixed(o)
        if moved:                                    # 組み合わせたあとに動かした分
            b = o.Placement.Base
            if max(abs(b.x), abs(b.y), abs(b.z)) > 1e-6 or any(_angles(o.Placement.Rotation)):
                add("adjust_solid", spot(o, {"object": sid}))
        open_now.discard(o.Name)
        ids[o.Name] = sid
        return sid

    visit(obj)
    return steps, ids


# ---------------------------------------------------------------- 寸法の候補と連動を考える
def _tail(offset):
    offset = _n(offset)
    return "{0}" if offset == 0 else f"{{0}} {'+' if offset > 0 else '-'} {abs(offset)}"


def suggest(steps, result):
    """利用者に見せる寸法の一覧。mode: input=入力欄 / link=連動 / fixed=固定"""
    by_id = {s["id"]: s for s in steps}
    main = by_id[result]
    while main["op"] in ("combine", "round_edges", "repeat", "adjust_solid"):
        main = by_id[main["args"].get("base") or main["args"]["object"]]
    plain = main["op"] == "create_primitive" and "rotation" not in main["args"]
    rows, used = [], set()

    def row(step, field, name, mode="input", source=None, template=""):
        name, k = clean_name(name), 2
        while name in used:
            name, k = f"{name.rstrip('0123456789')}{k}", k + 1
        used.add(name)
        rows.append({"id": step["id"], "field": field, "name": name, "value": get_field(step, field),
                     "mode": mode, "source": source, "template": template})

    def number(step, field):
        return next((i for i, r in enumerate(rows) if r["id"] == step["id"] and r["field"] == field), None)

    def fields(step):
        return [f for f in ("diameter", "length", "width", "radius", "radius2", "sides", "height") if f in step["args"]]

    for f in fields(main):
        row(main, f, JA[f])
    m, top = main["args"], number(main, "height")
    circled = {s["args"]["object"]: s["args"] for s in steps if s["op"] == "repeat" and s["args"]["mode"] == "circular"}
    for s in steps:
        a = s["args"]
        if s is main or s["op"] not in ("create_primitive", "create_extrusion", "round_edges", "repeat"):
            continue
        label = str(a.get("label", s["id"]))[:14]
        upright = plain and s["op"] == "create_primitive" and "rotation" not in a and top is not None
        same = upright and all(abs(a["position"][i] - m["position"][i]) < 1e-6 for i in (0, 1))
        for f in fields(s):
            mode, source, template = "input", None, ""
            if upright and f == "height":
                ceiling = m["position"][2] + m["height"]
                if a["position"][2] < ceiling - 1e-6 <= a["position"][2] + a["height"]:
                    mode, source, template = "link", top, _tail(a["height"] - m["height"])
            elif same and f in ("diameter", "length", "width") and number(main, f) is not None \
                    and 0.7 * m[f] <= a[f]:
                mode, source, template = "link", number(main, f), _tail(a[f] - m[f])
            row(s, f, base(f"{label}の{JA[f]}", f"{label} {JA[f]}"), mode, source, template)
        if upright and a["position"][2] >= m["position"][2] + m["height"] - 1e-6:
            row(s, "position_z", base(f"{label}の位置", f"{label} position"), "link", top, _tail(a["position"][2] - m["height"]))
        ring, wide = circled.get(s["id"]), number(main, "diameter")
        if upright and ring and wide is not None and [_n(v) for v in ring.get("center", [0, 0])] == m["position"][:2] == [0, 0]:
            for f in ("position_x", "position_y"):
                if abs(get_field(s, f)) > 1e-6:
                    row(s, f, base(f"{label}の{'横' if f[-1] == 'x' else '奥'}位置",
                        f"{label} {'X' if f[-1] == 'x' else 'Y'} position"), "link", wide,
                        f"{{0}} * {get_field(s, f)} / {m['diameter']}")
        for f in ("count", "size"):
            if f in a:
                row(s, f, base(f"{label}の{JA[f]}", f"{label} {JA[f]}"))
    seen = 0
    for r in rows:                                   # 入力欄が多すぎると使いにくいので、9個目からは固定
        if r["mode"] == "input":
            seen += 1
            if seen > 8:
                r["mode"] = "fixed"
    return rows


def rows_to_rules(rows):
    """画面で選んだ内容を、入力欄と式に直す。連動する相手が入力欄でなければ固定にする"""
    names = [clean_name(r["name"]) for r in rows]
    inputs = {names[i]: r["value"] for i, r in enumerate(rows) if r["mode"] == "input"}
    if len(inputs) != sum(r["mode"] == "input" for r in rows):
        raise ToolError(base("同じ名前の寸法が2つあります。別の名前にしてください。",
            "Two sizes have the same name. Give one of them another name."))
    rules = []
    for i, r in enumerate(rows):
        if r["mode"] == "input":
            rules.append((r["id"], r["field"], names[i]))
        elif r["mode"] == "link" and r["source"] is not None and rows[r["source"]]["mode"] == "input":
            rules.append((r["id"], r["field"], r["template"].format(names[r["source"]])))
    return inputs, rules


# ---------------------------------------------------------------- 検査・計算・作成
def plain(text, most):
    """画面に出す分類・メモ・組の名前。< > があると、画面が命令と取り違えることがあるので、全角に直す"""
    return str(text).replace("<", "＜").replace(">", "＞").strip()[:most]


def check(data):
    """ファイルの中身を検査する。少しでも決まりと違えば使わない"""
    bad = ToolError(base("このボタンのファイルは壊れているか、対応していない形式です。", "This button file is damaged or in an unsupported format."))
    try:
        if data["format"] != FORMAT or not isinstance(data["name"], str) or not 1 <= len(data["name"]) <= 40:
            raise bad
        if not 1 <= len(data["steps"]) <= MAX_STEPS or len(data["inputs"]) > 100 or len(data.get("image", "")) > MAX_IMAGE:
            raise bad
        names, seen = set(), set()
        for i in data["inputs"]:
            v = i["default"]
            if clean_name(i["name"]) != i["name"] or i["name"] in names or isinstance(v, bool) \
                    or not isinstance(v, (int, float)) or not math.isfinite(v) or not isinstance(i.get("whole", False), bool):
                raise bad
            names.add(i["name"])
        for s in data["steps"]:
            a = s["args"]
            if not re.fullmatch(r"s\d{1,4}", s["id"]) or s["id"] in seen or s["op"] not in OPS + ("fixed",) or not isinstance(a, dict):
                raise bad
            if s["op"] == "fixed" and not isinstance(a["brep"], str):
                raise bad
            refs = [a[k] for k in ("object", "base") if k in a] + list(a.get("tools", []))
            if any(r not in seen for r in refs):
                raise bad
            seen.add(s["id"])
        if data["result"] not in seen:
            raise bad
        for key, most in (("group", MAX_GROUP), ("note", MAX_NOTE)):
            if not isinstance(data.get(key, ""), str) or plain(data.get(key, ""), most) != data.get(key, ""):
                raise bad
        sets = data.get("sets", [])
        if not isinstance(sets, list) or len(sets) > MAX_SETS or len({s["name"] for s in sets}) != len(sets) \
                or any(not isinstance(s["name"], str) or not s["name"] or plain(s["name"], MAX_GROUP) != s["name"] for s in sets):
            raise bad
        for some in [s["values"] for s in sets] + [data.get("last", {})]:
            if not isinstance(some, dict) or not set(some) <= names \
                    or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in some.values()):
                raise bad
    except (KeyError, TypeError, AttributeError):
        raise bad
    return data


def _solve(value, values):
    if isinstance(value, dict):
        if set(value) != {"formula"}:
            raise ToolError(base("ボタンのファイルの式が正しくありません。", "A formula in the button file is not valid."))
        return _n(calc(value["formula"], values))
    return [_solve(v, values) for v in value] if isinstance(value, list) else value


def fill(data, given):
    """入力された寸法を確かめ、足りない分は保存した値で補う"""
    values = {i["name"]: i["default"] for i in data["inputs"]}
    for k, v in given.items():
        k = unicodedata.normalize("NFKC", str(k)).strip()
        if k not in values:
            raise ToolError(base(f"「{k}」という寸法はありません。使えるのは {'、'.join(values) or 'なし'} です。",
                f"There is no size named \"{k}\". Available: {', '.join(values) or 'none'}."))
        values[k] = v
    for i in data["inputs"]:
        if i.get("whole") and values[i["name"]] != int(values[i["name"]]):
            raise ToolError(base(f"「{i['name']}」は整数にしてください。", f"\"{i['name']}\" must be a whole number."))
    return values


def build(doc, data, values):
    """手順どおりに作る。取り消しの区切りは呼ぶ側で付ける"""
    names, before, obj = {}, tools._broken(doc), None
    for s in data["steps"]:
        args = {k: _solve(v, values) for k, v in s["args"].items() if k != "brep"}
        for k in WHOLE:
            if k in args:
                args[k] = int(round(args[k]))
        for k in ("object", "base"):
            if k in args:
                args[k] = names[args[k]]
        if "tools" in args:
            args["tools"] = [names[t] for t in args["tools"]]
        if "label" in args:
            args["label"] = str(args["label"])[:80] or base("部品", "Part")
        try:
            if s["op"] == "fixed":
                shape = Part.Shape()
                shape.importBrepFromString(s["args"]["brep"])
                obj = tools._add(doc, "Part::Feature", "AI_fixed", args, base("部品", "Part"))
                obj.Shape = shape
            elif s["op"] == "combine" and not args["tools"]:
                raise ToolError(base("組み合わせる相手がありません。", "There is nothing to combine with."))
            else:
                obj = tools.MAKERS[s["op"]](doc, toolspec.validate(s["op"], args))
            tools._finish(doc, obj, before)
        except ToolError as e:
            raise ToolError(base(f"「{args.get('label', s['id'])}」を作る所で止まりました。{e}",
                f"Stopped while building \"{args.get('label', s['id'])}\". {e}"))
        names[s["id"]] = obj.Name
    return doc.getObject(names[data["result"]])


def _build_marked(doc, data, values):
    """作って、あとで寸法を変えられるように、作り方と寸法を付ける。ファイルに保存しても残る"""
    before = {o.Name for o in doc.Objects}
    obj = build(doc, data, values)
    obj.Label = data["name"]
    doc.recompute()
    p = obj.Placement
    text = json.dumps({"button": {k: data[k] for k in ("format", "name", "inputs", "steps", "result")}, "values": values,
                       "made": [o.Name for o in doc.Objects if o.Name not in before],
                       "at": [p.Base.x, p.Base.y, p.Base.z] + list(p.Rotation.Q)}, ensure_ascii=False)
    if len(text) <= MAX_MADE:
        if not hasattr(obj, MADE):
            obj.addProperty("App::PropertyString", MADE, "AI", base("作ったボタンと寸法", "Button and sizes it was made with"))
        setattr(obj, MADE, text)
        obj.setEditorMode(MADE, 2)
    return obj


def _whole_change(doc, title, func):
    """1回の「元に戻す」で全部取り消せるようにして動かす。失敗したら、何も変えない"""
    doc.openTransaction("KOTOHORI: " + title)
    try:
        obj = func()
        doc.commitTransaction()
    except Exception:
        doc.abortTransaction()
        doc.recompute()
        raise
    return obj


def press(doc, data, given):
    """ボタンを押したとき"""
    values = fill(check(data), given)
    return _whole_change(doc, base(f"ボタン「{data['name']}」", f"Button \"{data['name']}\""), lambda: _build_marked(doc, data, values))


def origin(obj):
    """ボタンで作った物なら (ボタンの内容, 寸法, 作った物の名前, できたときの位置)。違えば None"""
    try:
        info = json.loads(getattr(obj, MADE, "") or "{}")
        data, at = check(info["button"]), [float(v) for v in info["at"]]
        if len(at) != 7 or not all(map(math.isfinite, at)) or not all(isinstance(n, str) for n in info["made"]):
            return None
        return data, fill(data, info["values"]), info["made"], FreeCAD.Placement(FreeCAD.Vector(*at[:3]), FreeCAD.Rotation(*at[3:]))
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, ToolError):
        return None


def resize(doc, obj, given):
    """ボタンで作った物を、同じ場所で、寸法を変えて作り直す。動かした分と色は引き継ぐ"""
    found = origin(obj)
    if found is None:
        raise ToolError(base(f"「{obj.Label}」は、ボタンで作った物ではありません。", f"\"{obj.Label}\" was not made with a button."))
    data, values, made, at = found
    values = fill(data, dict(values, **given))
    parts = [o for o in map(doc.getObject, made) if o is not None] if obj.Name in made else [obj]                # 写しなら、元の部品には触らない
    own, homes = {o.Name for o in parts}, []
    for o in parts:
        for user in o.InList:
            if user.Name in own:
                continue
            if user.TypeId not in ("App::Part", "App::DocumentObjectGroup"):
                raise ToolError(base(f"「{o.Label}」は「{user.Label}」に使われているので、作り直せません。使う前まで元に戻すか、新しく作ってください。",
                    f"\"{o.Label}\" is used by \"{user.Label}\", so it cannot be rebuilt. Undo to before it was used, or build a new one."))
            if o is obj or o.Name == obj.Name:
                homes.append(user)
    moved, label, view = obj.Placement.multiply(at.inverse()), obj.Label, getattr(obj, "ViewObject", None)
    look = {k: getattr(view, k) for k in ("ShapeColor", "LineColor", "Transparency", "Visibility") if view is not None and hasattr(view, k)}

    def again():
        new = _build_marked(doc, data, values)
        for o in reversed(parts):                    # 使う側から先に消す
            doc.removeObject(o.Name)
        new.Placement = moved.multiply(new.Placement)
        new.Label = label
        for home in homes:
            home.addObject(new)
        for k, v in look.items():
            setattr(new.ViewObject, k, v)
        doc.recompute()
        return new
    return _whole_change(doc, base(f"「{label}」の寸法を変える", f"Resize \"{label}\""), again)


def _trial(data, values):
    """見えない場所で試しに作り、体積と大きさを返す"""
    active = FreeCAD.ActiveDocument
    doc = FreeCAD.newDocument("KOTOHORI_Trial", hidden=True, temp=True)
    try:
        s = build(doc, data, values).Shape
        b = s.BoundBox
        return [s.Volume, b.XLength, b.YLength, b.ZLength]
    finally:
        FreeCAD.closeDocument(doc.Name)
        if active is not None:
            FreeCAD.setActiveDocument(active.Name)


def make(doc, obj, name, inputs, rules, steps, result, image=""):
    """レシピを作り、同じ形ができることを確かめる。(レシピ, 注意の一覧) を返す"""
    inputs = {clean_name(k): v for k, v in inputs.items()}
    by_id, used, done = {s["id"]: s for s in steps}, set(), set()
    for sid, field, formula in rules:
        now = get_field(by_id[sid], field)
        label = by_id[sid]["args"].get("label", sid)
        if now is None or isinstance(now, dict) or (sid, field) in done:
            raise ToolError(base(f"「{label}」の {field} には式を付けられません。", f"{field} of \"{label}\" cannot have a formula."))
        formula = unicodedata.normalize("NFKC", formula).strip()
        got = calc(formula, inputs)
        if abs(got - now) > max(1e-4, abs(now) * 1e-6):
            raise ToolError(base(f"「{label}」の {field} は今 {now} ですが、式「{formula}」の答えは {_n(got)} です。",
                f"{field} of \"{label}\" is now {now}, but the formula \"{formula}\" gives {_n(got)}."))
        used |= {n.id for n in ast.walk(ast.parse(formula, mode="eval")) if isinstance(n, ast.Name)}
        done.add((sid, field))
    idle = [k for k in inputs if k not in used]
    if idle:
        raise ToolError(base(f"「{'、'.join(idle)}」は、どの式にも使われていません。", f"Not used in any formula: {', '.join(idle)}."))
    whole = {f for _, field, f in rules if field in WHOLE}
    for sid, field, formula in rules:
        set_field(by_id[sid], field, {"formula": unicodedata.normalize("NFKC", formula).strip()})
    data = check({"format": FORMAT, "name": name.strip()[:40], "result": result, "steps": steps, "image": image,
                  "inputs": [{"name": k, "default": _n(v), "whole": k in whole} for k, v in inputs.items()]})
    start = {i["name"]: i["default"] for i in data["inputs"]}
    b = obj.Shape.BoundBox
    want, got = [obj.Shape.Volume, b.XLength, b.YLength, b.ZLength], _trial(data, start)
    if any(abs(x - y) > max(0.02, abs(x) * 1e-3) for x, y in zip(want, got)):
        raise ToolError(base("読み取った作り方で作り直すと、今の形と違う形になりました。間違ったボタンになるため、保存しませんでした。",
            "Rebuilding from the steps that were read gave a different shape. It was not saved, because the button would be "
            "wrong."))
    notes = []
    if len(steps) <= 40:                             # 少し大きくしても作れるか、1つずつ試す
        for i in data["inputs"][:10]:
            v = i["default"] + 1 if i["whole"] else i["default"] * 1.1
            try:
                _trial(data, dict(start, **{i["name"]: v}))
            except Exception:
                notes.append(base(f"「{i['name']}」を少し大きくすると、作れないことがあります。", f"Making \"{i['name']}\" a little larger may fail."))
    fixed = [s["args"]["label"] for s in steps if s["op"] == "fixed"]
    if fixed:
        notes.append(base(f"作り方が分からない {len(fixed)} 個の部品は、今の形のまま固定しました（{'、'.join(map(str, fixed[:5]))}）。",
            f"{len(fixed)} part(s) whose steps are unknown were kept in their current shape ({', '.join(map(str, fixed[:5]))})."))
    return data, notes


def save_from_ai(doc, a):
    obj = tools._solid(doc, a["object"])
    old = {}
    if os.path.exists(path_of(a["name"])):
        if not a.get("replace"):
            raise ToolError(base(f"「{a['name']}」というボタンはもうあります。別の名前にしてください。利用者が入れ替えを望んでいるときだけ、replace を true にします。",
                f"A button named \"{a['name']}\" already exists. Choose another name. Set replace to true only if the user wants to replace it."))
        try:
            old = load(a["name"])
        except ToolError:
            pass
    steps, ids = extract(doc, obj)
    result = ids[obj.Name]
    if ("inputs" in a) != ("formulas" in a):
        raise ToolError(base("inputs と formulas は、両方渡すか、両方省いてください。", "Give both inputs and formulas, or neither."))
    if "inputs" in a:
        inputs, rules = a["inputs"], []
        for f in a["formulas"]:
            inside = [x for x in map(doc.getObject, ids) if x is not None and f["object"] in (x.Name, x.Label)]
            o = inside[0] if len(inside) == 1 else tools._find(doc, f["object"])
            if o.Name not in ids:
                raise ToolError(base(f"「{f['object']}」は、この立体の部品ではありません。", f"\"{f['object']}\" is not part of this solid."))
            rules.append((ids[o.Name], f["field"], f["formula"]))
    else:
        inputs, rules = rows_to_rules(suggest(steps, result))
    data, notes = make(doc, obj, a["name"], inputs, rules, steps, result, picture(doc, obj))
    inherit(data, old, a)
    save(data)
    return {"saved_button": data["name"], "inputs": {i["name"]: i["default"] for i in data["inputs"]}, "notes": notes}


def inherit(data, old, new):
    """入れ替えるとき、分類とメモ、まだ使える寸法の組を引き継ぐ"""
    for key, most in (("group", MAX_GROUP), ("note", MAX_NOTE)):
        text = plain(new.get(key) or old.get(key, ""), most)
        if text:
            data[key] = text
    names = {i["name"] for i in data["inputs"]}
    sets = [s for s in old.get("sets", []) if set(s["values"]) <= names]
    if sets:
        data["sets"] = sets


def _tidy_picture(path):
    """右上に写る向き切り替えの立方体を消し、ボタンの大きさに縮める"""
    from .qt import QtCore, QtGui
    image = QtGui.QImage(path)
    pen = QtGui.QPainter(image)
    pen.fillRect(image.width() - 300, 0, 300, 300, QtGui.QColor("white"))
    pen.end()
    image.scaled(224, 168, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation).save(path, "PNG")


def picture(doc, obj):
    """ボタンに付ける小さな画像。作れなくても保存は続ける"""
    import base64
    import tempfile
    gui = tools._gui()
    view = gui.getDocument(doc.Name).ActiveView if gui else None
    if view is None or not hasattr(view, "saveImage"):
        return ""
    shown = [o for o in doc.Objects if getattr(o, "ViewObject", None) is not None and o.ViewObject.Visibility and o is not obj]
    was, camera = obj.ViewObject.Visibility, view.getCamera()
    picked = [s.ObjectName for s in gui.Selection.getSelectionEx(doc.Name)]
    fd, path = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    try:
        gui.Selection.clearSelection()               # 選択中の緑色を写さない
        for o in shown:
            o.ViewObject.Visibility = False
        obj.ViewObject.Visibility = True
        view.viewIsometric()
        view.fitAll()
        gui.updateGui()
        view.saveImage(path, 1600, 1200, "White")
        _tidy_picture(path)
        with open(path, "rb") as f:
            text = base64.b64encode(f.read()).decode("ascii")
        return text if len(text) <= MAX_IMAGE else ""
    except Exception as e:
        FreeCAD.Console.PrintWarning(base(f"[KOTOHORI] ボタンの画像を作れませんでした: {e}\n",
            f"[KOTOHORI] The button image could not be made: {e}\n"))
        return ""
    finally:
        for o in shown:
            o.ViewObject.Visibility = True
        obj.ViewObject.Visibility = was
        view.setCamera(camera)
        for n in picked:
            gui.Selection.addSelection(doc.Name, n)
        os.remove(path)


# ---------------------------------------------------------------- ファイル
def folder():
    return os.path.join(FreeCAD.getUserAppDataDir(), "KOTOHORI", "buttons")


def path_of(name):
    safe = unicodedata.normalize("NFKC", str(name)).strip(" .")
    if not re.fullmatch(r"[\w\- ().]{1,40}", safe) or re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", safe):
        raise ToolError(base("ボタンの名前には、文字、数字、-、_ だけを使ってください（40文字まで）。",
            "Use only letters, numbers, - and _ in the button name (up to 40 characters)."))
    return os.path.join(folder(), safe + ".json")


def write(data, path):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def read(path):
    try:
        if os.path.getsize(path) > MAX_BYTES:
            raise ToolError(base("ファイルが大きすぎます。", "The file is too large."))
        with open(path, encoding="utf-8-sig") as f:
            return check(json.load(f))
    except (OSError, ValueError, RecursionError):
        raise ToolError(base("ボタンのファイルを読めませんでした。", "The button file could not be read."))


def save(data, keep=True):
    """書き込む。keep なら、書き換える前の内容を控えに残す"""
    from . import store
    path = path_of(data["name"])
    os.makedirs(folder(), exist_ok=True)
    if keep:
        store.put_aside(data["name"])
    write(data, path)
    return path


def load(name):
    path = path_of(name)
    if not os.path.isfile(path):
        raise ToolError(base(f"「{name}」というボタンはありません。", f"There is no button named \"{name}\"."))
    return read(path)


def load_all():
    """(使えるボタン, 読めなかったファイルの名前)"""
    good, bad = [], []
    if os.path.isdir(folder()):
        for f in sorted(os.listdir(folder())):
            if f.endswith(".json"):
                try:
                    good.append(read(os.path.join(folder(), f)))
                except ToolError:
                    bad.append(f)
    return good, bad


def remove(name):
    """消す。あとで戻せるよう、控えに残してから消す"""
    from . import store
    store.put_aside(name)
    os.remove(path_of(name))

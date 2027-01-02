# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
"""AIに見せる「道具の一覧」と、受け取った値の検査。FreeCADがなくても読み込める。"""
import math

if __package__:
    from .lang import ai, base
else:                        # 通訳プログラムから、単独のファイルとして読まれたとき
    from lang import ai, base

VERSION = "0.5.0"
FIELDS = ["length", "width", "height", "radius", "radius2", "diameter", "sides", "count", "size",
          "position_x", "position_y", "position_z", "step_x", "step_y", "step_z"]

INSTRUCTIONS = (
    ai("FreeCADの画面で3Dモデルを作る道具です。単位はmmと度。Zが上で、3Dプリント用の物は底面をZ=0に置きます。"
    "利用者には日本語で、初心者にも分かる言葉で説明してください。"
    "寸法が分からない所は勝手に決めず、聞くか、決めた値を伝えてください。"
    "切り取り用の立体は、面が重ならないよう上下に1mmほど突き抜けさせます。"
    "角の丸めは最後に行います。形を作ったら look_at_model で見た目を確かめ、"
    "check_model で体積と大きさを確かめてから、できたと伝えてください。",
        "Tools for building 3D models on the FreeCAD screen. Units are mm and degrees. Z is up; put the bottom of "
        "3D-printed parts at Z=0. Reply in the user's language, in words a beginner understands. If a dimension is "
        "unknown, ask, or say which value you chose. Make cutting bodies stick out about 1 mm above and below so faces "
        "do not coincide. Round edges last. After building, check the look with look_at_model and the volume and size "
        "with check_model before saying it is done.")
)


def _num(text, lo=None, hi=None, positive=False):
    d = {"type": "number", "description": text}
    if positive:
        d["exclusiveMinimum"] = 0
    if lo is not None:
        d["minimum"] = lo
    d["maximum"] = 100000 if hi is None else hi
    if lo is None and not positive:
        d["minimum"] = -100000
    return d


def _vec(text, n=3):
    return {"type": "array", "items": _num(ai("数値", "Number")), "minItems": n, "maxItems": n, "description": text}


def _str(text, enum=None):
    d = {"type": "string", "description": text, "maxLength": 80, "minLength": 1}
    if enum:
        d["enum"] = enum
    return d


_OBJ = _str(ai("対象の名前（list_objects の name または label）",
    "Target object (its name or label from list_objects)"))
_LABEL = _str(ai("モデルツリーに出す分かりやすい名前", "Clear name to show in the model tree"))
_POS = _vec(ai("位置 [x, y, z] mm。省略すると原点", "Position [x, y, z] in mm. Default: origin"))
_ROT = _vec(ai("回転 [x軸, y軸, z軸] 度。省略すると回転なし", "Rotation [about x, y, z] in degrees. Default: none"))
_SIZES = {
    "length": _num(ai("X方向の長さ", "Length along X"), positive=True), "width": _num(ai("Y方向の幅", "Width along Y"), positive=True),
    "height": _num(ai("Z方向の高さ", "Height along Z"), positive=True), "radius": _num(ai("半径。直径ではない", "Radius, not diameter"), positive=True),
    "diameter": _num(ai("直径。cylinderとsphereで、radiusの代わりに使える", "Diameter. Can replace radius for cylinder and sphere"), positive=True),
    "radius2": _num(ai("円錐の上の半径（0で尖る）、またはトーラスの太さの半径",
        "Top radius of a cone (0 makes a point), or tube radius of a torus"), lo=0),
    "sides": {"type": "integer", "minimum": 3, "maximum": 100, "description": ai("多角柱の角の数", "Number of sides of the prism")},
}


def _tool(name, title, text, props=None, required=(), read=False, destroy=False):
    return {
        "name": name, "title": title, "description": text,
        "inputSchema": {"type": "object", "properties": props or {}, "required": list(required),
                        "additionalProperties": False},
        "annotations": {"title": title, "readOnlyHint": read, "destructiveHint": destroy,
                        "openWorldHint": False},
    }


TOOLS = [
    _tool("list_objects", base("一覧を見る", "List objects"), ai("今のドキュメントにある立体の名前、寸法、位置、大きさを返す。",
        "Returns the name, dimensions, position and size of each solid in the current document."), read=True),
    _tool("create_primitive", base("基本の立体を作る", "Create a basic solid"),
          ai("箱、円柱、円錐、球、トーラス、多角柱を作る。必要な寸法: box=length,width,height / "
          "cylinder=radius,height / cone=radius,radius2,height / sphere=radius / torus=radius,radius2 / "
          "prism=sides,radius(角までの半径),height。cylinderとsphereは、radiusの代わりにdiameter（直径）でもよい。"
          "positionは、どの種類も底面の中心（球とトーラスは立体の中心）。",
              "Creates a box, cylinder, cone, sphere, torus or prism. Required sizes: box=length,width,height / "
              "cylinder=radius,height / cone=radius,radius2,height / sphere=radius / torus=radius,radius2 / prism=sides,radius "
              "(to the corners),height. Cylinder and sphere also accept diameter instead of radius. position is the center of "
              "the bottom for every kind (sphere and torus: center of the solid)."),
          dict({"kind": _str(ai("種類", "Kind"), ["box", "cylinder", "cone", "sphere", "torus", "prism"]),
                "label": _LABEL, "position": _POS, "rotation": _ROT}, **_SIZES),
          ["kind"]),
    _tool("create_extrusion", base("輪郭を押し出す", "Extrude an outline"),
          ai("XY平面の折れ線の輪郭（自動で閉じる）をZ方向へ押し出す。輪郭は交差しないこと。",
              "Extrudes a polyline outline on the XY plane (closed automatically) along Z. The outline must not cross itself."),
          {"points": {"type": "array", "items": _vec("[x, y]", 2), "minItems": 3, "maxItems": 500,
                      "description": ai("輪郭の点を順番に", "Outline points in order")},
           "height": _SIZES["height"], "label": _LABEL, "position": _POS, "rotation": _ROT}, ["points", "height"]),
    _tool("create_revolution", base("断面を1周回す", "Revolve a profile"),
          ai("断面の点 [半径, 高さ] をZ軸のまわりに1周回す。コップ、つまみ、花瓶など。半径は0以上。",
              "Revolves profile points [radius, height] once around the Z axis, for cups, knobs, vases and so on. Radius must "
              "be 0 or more."),
          {"points": {"type": "array", "items": _vec(ai("[半径, 高さ]", "[radius, height]"), 2), "minItems": 3, "maxItems": 500,
                      "description": ai("断面の点を順番に。自動で閉じる", "Profile points in order. Closed automatically")},
           "label": _LABEL, "position": _POS, "rotation": _ROT}, ["points"]),
    _tool("combine", base("立体を組み合わせる", "Combine solids"),
          ai("cut=baseからtoolsを切り取る、fuse=合体、common=重なった部分だけ残す。元の立体は隠れて残る。",
              "cut = remove tools from base, fuse = join, common = keep only the overlap. The originals stay, hidden."),
          {"operation": _str(ai("組み合わせ方", "Operation"), ["cut", "fuse", "common"]), "base": _OBJ,
           "tools": {"type": "array", "items": _OBJ, "minItems": 1, "maxItems": 100,
                     "description": ai("相手の立体の名前", "Names of the other solids")}, "label": _LABEL}, ["operation", "base", "tools"]),
    _tool("repeat", base("並べて複製する", "Repeat in a pattern"),
          ai("立体を等間隔に並べ、1つのまとまりにする。circular=Z軸に平行な軸のまわりに360度を等分、"
          "linear=stepの間隔で直線に並べる。できた物は combine の相手に使える。",
              "Places evenly spaced copies and groups them. circular = divides 360 degrees around an axis parallel to Z, "
              "linear = a straight row spaced by step. The result can be used in combine."),
          {"object": _OBJ, "mode": _str(ai("並べ方", "Pattern"), ["circular", "linear"]),
           "count": {"type": "integer", "minimum": 2, "maximum": 500, "description": ai("個数（元の1個を含む）", "Count, including the original")},
           "center": _vec(ai("circularの中心 [x, y]。省略すると原点", "Center [x, y] for circular. Default: origin"), 2), "step": _vec(ai("linearの間隔 [x, y, z] mm", "Spacing [x, y, z] in mm for linear")),
           "label": _LABEL}, ["object", "mode", "count"]),
    _tool("round_edges", base("角を丸める・面取りする", "Round or bevel edges"),
          ai("fillet=丸める、chamfer=斜めに落とす。edges: top=一番上の縁、bottom=一番下の縁、vertical=縦の角、"
          "all=すべて。細かく選ぶときは edge_numbers（check_modelで分かる番号）を使う。",
              "fillet = round, chamfer = bevel. edges: top = topmost rim, bottom = lowest rim, vertical = upright corners, all "
              "= every edge. For finer choice use edge_numbers (shown by check_model)."),
          {"object": _OBJ, "style": _str(ai("仕上げ", "Finish"), ["fillet", "chamfer"]), "size": _num(ai("半径または幅", "Radius or width"), positive=True),
           "edges": _str(ai("場所", "Where"), ["top", "bottom", "vertical", "all"]),
           "edge_numbers": {"type": "array", "items": {"type": "integer", "minimum": 1, "maximum": 100000},
                            "minItems": 1, "maxItems": 500, "description": ai("縁の番号", "Edge numbers")}, "label": _LABEL},
          ["object", "style", "size"]),
    _tool("adjust_solid", base("寸法や位置を変える", "Change size or position"),
          ai("作った立体の寸法、位置、名前を変える。寸法を変えられるのは create_primitive で作った立体。"
          "それを使った組み合わせにも自動で反映される。変えたい項目だけを渡す。",
              "Changes the size, position or name of a solid. Sizes can be changed on solids made with create_primitive, and "
              "combinations that use them update automatically. Pass only what should change."),
          dict({"object": _OBJ, "label": _LABEL, "position": _POS, "rotation": _ROT}, **_SIZES), ["object"]),
    _tool("remove_solid", base("削除する", "Delete"), ai("このツールで作った立体を消す。ほかの立体に使われている物と、"
          "利用者が自分で作った物は消せない。",
        "Deletes a solid made with these tools. Solids used by others, and those the user made, cannot be deleted."), {"object": _OBJ}, ["object"], destroy=True),
    _tool("undo", base("AIの操作を1つ取り消す", "Undo one AI action"), ai("直前の操作がAIによるものなら、元に戻す。", "Undoes the last action if the AI did it.")),
    _tool("check_model", base("形を検査する", "Check the shape"),
          ai("体積、大きさ、立体の数、3Dプリントの前に直すべき点、縁の番号と位置を調べる。",
              "Reports volume, size, number of solids, problems to fix before 3D printing, and edge numbers and positions."),
          {"object": _OBJ}, ["object"], read=True),
    _tool("look_at_model", base("画面を見る", "Look at the view"), ai("3Dビューの画像を返す。形ができたか、目で確かめるときに使う。",
        "Returns an image of the 3D view. Use it to see whether the shape came out right."),
          {"direction": _str(ai("見る向き", "Direction"), ["isometric", "top", "bottom", "front", "rear", "left", "right"])}, read=True),
    _tool("export_model", base("ファイルに書き出す", "Export to a file"),
          ai("「ドキュメント」の中の KOTOHORI フォルダへ保存する。stl=3Dプリント用、step=ほかのCAD用、"
          "fcstd=FreeCADの控え。同じ名前があるときは番号を付け、上書きしない。",
              "Saves to the KOTOHORI folder in Documents. stl = 3D printing, step = other CAD software, fcstd = FreeCAD "
              "backup. If the name exists, a number is added; nothing is overwritten."),
          {"object": _OBJ, "format": _str(ai("形式", "Format"), ["stl", "step", "fcstd"]),
           "file_name": _str(ai("拡張子なしのファイル名", "File name without extension"))}, ["format", "file_name"]),
    _tool("save_as_button", base("作り方をボタンにする", "Save as a button"),
          ai("できた立体の作り方を保存し、次からは寸法を入れるだけで作れるボタンにする。利用者が頼んだときだけ使う。"
          "inputs は利用者が変えられる寸法の名前と今の値。formulas は、その寸法に合わせて動く値の式"
          "（例: 穴の高さは 厚さ + 2、コースターの直径は 直径）。式の答えは今の値と一致すること。"
          "inputs の寸法は、必ずどれかの式で使う。inputs と formulas を省くと自動で決める。",
              "Saves how a finished solid was made as a button that rebuilds it from typed sizes. Use only when the user asks. "
              "inputs are the sizes the user can change, with their current values. formulas are expressions for values that "
              "follow them (e.g. hole height is thickness + 2, coaster diameter is diameter). Each formula must equal the "
              "current value. Every input must be used in some formula. Omit both inputs and formulas to decide automatically."),
          {"object": _OBJ, "name": _str(ai("ボタンの名前", "Button name")),
           "inputs": {"type": "object", "additionalProperties": _num(ai("今の値", "Current value")), "description": ai("例: {\"直径\": 90, \"厚さ\": 5}", "e.g. {\"diameter\": 90, \"thickness\": 5}")},
           "formulas": {"type": "array", "minItems": 1, "maxItems": 300, "description": ai("寸法と式の組", "Pairs of a value and its formula"),
                        "items": {"type": "object", "required": ["object", "field", "formula"], "additionalProperties": False,
                                  "properties": {"object": _OBJ, "field": _str(ai("変わる値", "Value that changes"), FIELDS),
                                                 "formula": {"type": "string", "minLength": 1, "maxLength": 200,
                                                             "description": ai("inputsの名前と + - * / ( ) min max", "Input names with + - * / ( ) min max")}}}},
           "group": dict(_str(ai("ボタンの分類（例: 台所）。省いてよい", "Group for the button (e.g. Kitchen). Optional")), maxLength=30),
           "note": dict(_str(ai("使い方や材料のメモ。省いてよい", "Note about use or material. Optional")), maxLength=300),
           "replace": {"type": "boolean", "description": ai("同じ名前のボタンを入れ替える。利用者が頼んだときだけ true。前の内容は控えに残る",
                                                               "Replace the button with the same name. Only when the user asks. The old one is kept in the history")}},
          ["object", "name"]),
    _tool("list_buttons", base("ボタンの一覧を見る", "List buttons"), ai("保存してあるボタンの名前と、入れられる寸法を返す。分類、メモ、名前を付けた寸法の組もあれば返す。", "Returns the names of saved buttons and the sizes they accept. Also their group, note and named sets of sizes."), read=True),
    _tool("press_button", base("ボタンで作る", "Make with a button"), ai("保存してあるボタンを使って立体を作る。set は名前を付けた寸法の組。values に無い寸法は、set か、保存したときの値になる。",
        "Builds a solid with a saved button. set is a named set of sizes. Sizes missing from values come from the set, or keep their saved values."),
          {"name": _str(ai("ボタンの名前", "Button name")), "values": {"type": "object", "additionalProperties": _num(ai("値", "Value")),
                                             "description": ai("変える寸法だけ。例: {\"直径\": 80}", "Only the sizes to change. e.g. {\"diameter\": 80}")},
           "set": _str(ai("寸法の組の名前。省いてよい", "Name of a set of sizes. Optional"))}, ["name"]),
    _tool("resize_button_solid", base("ボタンで作った物の寸法を変える", "Resize what a button made"),
          ai("ボタンで作った立体を、同じ場所で寸法を変えて作り直す。values に無い寸法は、今の値のまま。",
              "Rebuilds a solid made with a button, in the same place, with other sizes. Sizes missing from values stay as they are."),
          {"object": _OBJ, "values": {"type": "object", "additionalProperties": _num(ai("値", "Value")), "description": ai("変える寸法だけ", "Only the sizes to change")}}, ["object", "values"]),
]
BY_NAME = {t["name"]: t for t in TOOLS}


class ToolError(Exception):
    """利用者とAIに、そのまま見せてよい日本語のエラー"""


def _check(value, spec, where):
    kind = spec["type"]
    if kind in ("number", "integer"):
        ok = isinstance(value, (int, float)) and not isinstance(value, bool)
        if not ok or not math.isfinite(value) or (kind == "integer" and value != int(value)):
            raise ToolError(base(f"{where} は{'整数' if kind == 'integer' else '数値'}で指定してください。",
                f"{where} must be {'a whole number' if kind == 'integer' else 'a number'}."))
        if "exclusiveMinimum" in spec and value <= spec["exclusiveMinimum"]:
            raise ToolError(base(f"{where} は {spec['exclusiveMinimum']} より大きくしてください。",
                f"{where} must be greater than {spec['exclusiveMinimum']}."))
        if "minimum" in spec and value < spec["minimum"]:
            raise ToolError(base(f"{where} は {spec['minimum']} 以上にしてください。", f"{where} must be {spec['minimum']} or more."))
        if "maximum" in spec and value > spec["maximum"]:
            raise ToolError(base(f"{where} は {spec['maximum']} 以下にしてください。", f"{where} must be {spec['maximum']} or less."))
        return int(value) if kind == "integer" else float(value)
    if kind == "boolean":
        if not isinstance(value, bool):
            raise ToolError(base(f"{where} は true か false で指定してください。", f"{where} must be true or false."))
        return value
    if kind == "string":
        if not isinstance(value, str) or not value.strip():
            raise ToolError(base(f"{where} は文字で指定してください。", f"{where} must be text."))
        if len(value) > spec.get("maxLength", 80):
            raise ToolError(base(f"{where} が長すぎます。", f"{where} is too long."))
        if "enum" in spec and value not in spec["enum"]:
            raise ToolError(base(f"{where} は {'、'.join(spec['enum'])} のどれかにしてください。",
                f"{where} must be one of: {', '.join(spec['enum'])}."))
        return value.strip()
    if kind == "array":
        if not isinstance(value, list) or not spec["minItems"] <= len(value) <= spec["maxItems"]:
            raise ToolError(base(f"{where} の個数は {spec['minItems']}〜{spec['maxItems']} 個にしてください。",
                f"{where} must have {spec['minItems']} to {spec['maxItems']} items."))
        return [_check(v, spec["items"], base(f"{where}[{i + 1}番目]", f"{where}[item {i + 1}]")) for i, v in enumerate(value)]
    if kind == "object":
        if not isinstance(value, dict) or len(value) > 100:
            raise ToolError(base(f"{where} は、名前と値の組で指定してください。", f"{where} must be pairs of a name and a value."))
        extra, props = spec.get("additionalProperties"), spec.get("properties", {})
        lost = [k for k in spec.get("required", []) if value.get(k) is None]
        if lost or (not extra and set(value) - set(props)):
            raise ToolError(base(f"{where} の項目が正しくありません。", f"{where} has wrong or missing items."))
        return {str(k): _check(v, props.get(k) or extra, base(f"{where}の{k}", f"{where}: {k}")) for k, v in value.items()}
    raise ToolError(base(f"{where} の形式が分かりません。", f"The format of {where} is unknown."))


def validate(name, args):
    """知らない道具、知らない項目、範囲外の値をすべて断る"""
    if name not in BY_NAME:
        raise ToolError(base(f"{name} という道具はありません。", f"There is no tool named {name}."))
    if not isinstance(args, dict):
        raise ToolError(base("値の渡し方が正しくありません。", "The values were not passed correctly."))
    schema = BY_NAME[name]["inputSchema"]
    unknown = [k for k in args if k not in schema["properties"]]
    if unknown:
        raise ToolError(base(f"使えない項目があります: {'、'.join(map(str, unknown))}",
            f"Unknown items: {', '.join(map(str, unknown))}"))
    missing = [k for k in schema["required"] if args.get(k) is None]
    if missing:
        raise ToolError(base(f"足りない項目があります: {'、'.join(missing)}", f"Missing items: {', '.join(missing)}"))
    return {k: _check(v, schema["properties"][k], k) for k, v in args.items() if v is not None}

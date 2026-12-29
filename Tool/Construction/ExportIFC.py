# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Tool/Construction/ExportIFC.py
import datetime
import os
import time
import uuid

import FreeCAD
import FreeCADGui

from Core.QtCompat import QtWidgets
import Core.Progress as Progress
from Core.Controller import TranslatedInputDialog, translate_text
from Core.Language import get_language

_GUID_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$"


# ----------------------------------------------------------------------
# IFC (STEP形式) の書式
# ----------------------------------------------------------------------
def ifc_guid(value):
    """UUID を IFC の22文字の GlobalId に変換する"""
    n = value.int
    chars = []
    for _ in range(22):
        chars.append(_GUID_CHARS[n % 64])
        n //= 64
    return "".join(reversed(chars))


def ifc_text(text):
    """文字列を STEP の書式にする（引用符・円記号・日本語をエスケープ）"""
    out = []
    wide = []

    def _flush():
        if wide:
            out.append("\\X2\\" + "".join(wide) + "\\X0\\")
            wide.clear()

    for ch in str(text):
        code = ord(ch)
        if 32 <= code <= 126:
            _flush()
            out.append({"'": "''", "\\": "\\\\"}.get(ch, ch))
        elif code > 0xFFFF:
            _flush()
            out.append(f"\\X4\\{code:08X}\\X0\\")
        else:
            wide.append(f"{code:04X}")
    _flush()
    return "'" + "".join(out) + "'"


def _real(value):
    return f"{value:.6f}"


class IfcWriter:
    """番号を自動で割り当てながら IFC4 の要素を書き出す"""

    def __init__(self):
        self.lines = []

    def add(self, entity, *args):
        self.lines.append(f"#{len(self.lines) + 1}={entity}({','.join(args)});")
        return f"#{len(self.lines)}"

    def point(self, x, y, z):
        return self.add("IFCCARTESIANPOINT", f"({_real(x)},{_real(y)},{_real(z)})")

    def local_placement(self, parent, origin):
        axis = self.add("IFCAXIS2PLACEMENT3D", self.point(*origin), "$", "$")
        return self.add("IFCLOCALPLACEMENT", parent or "$", axis)


# ----------------------------------------------------------------------
# 形状の取得
# ----------------------------------------------------------------------
def collect_objects(selection):
    """選択をグループの中まで展開し、(形状を持つ要素, 出力できなかった要素名) を返す"""
    found, ignored, seen = [], [], set()

    def _walk(obj):
        key = (obj.Document.Name, obj.Name)
        if key in seen:
            return
        seen.add(key)
        children = getattr(obj, "Group", None)
        # PartDesign の Body は途中の形状を含むため、完成形状だけを使う
        if children and obj.TypeId != "PartDesign::Body":
            for child in children:
                if getattr(getattr(child, "ViewObject", None), "Visibility", True):
                    _walk(child)
            return
        mesh = getattr(obj, "Mesh", None)
        shape = getattr(obj, "Shape", None)
        if mesh is not None and hasattr(mesh, "Topology") and mesh.CountFacets > 0:
            found.append(obj)
        elif shape is not None and not shape.isNull() and shape.Faces:
            found.append(obj)
        else:
            ignored.append(obj.Label)

    for item in selection:
        _walk(item)
    return found, ignored


def _parent_transform(obj):
    """App::Part などの親が移動・回転している場合、その変換を返す（不要なら None）"""
    try:
        diff = obj.getGlobalPlacement().multiply(obj.Placement.inverse())
        if diff.Base.Length > 1e-6 or abs(diff.Rotation.Angle) > 1e-9:
            return diff
    except Exception:
        pass
    return None


def get_triangles(obj):
    """
    (点の一覧 [mm], 三角形の一覧, 閉じた立体か) を返す。
    同じ位置の点を統合し、つぶれた三角形を除き、閉じた立体では面を外向きにそろえる。
    """
    mesh = getattr(obj, "Mesh", None)
    if mesh is not None and hasattr(mesh, "Topology"):
        raw_pts, raw_tris = mesh.Topology
    else:
        # 曲面の分割の細かさ: 大きさの1/10000（0.1～5mm）
        deflection = min(5.0, max(0.1, obj.Shape.BoundBox.DiagonalLength * 1e-4))
        raw_pts, raw_tris = obj.Shape.tessellate(deflection)

    move = _parent_transform(obj)
    points, index_of, remap = [], {}, []
    for p in raw_pts:
        q = move.multVec(p) if move is not None else p
        key = (round(q.x, 3), round(q.y, 3), round(q.z, 3))
        if key not in index_of:
            index_of[key] = len(points)
            points.append(key)
        remap.append(index_of[key])

    tris = []
    for t in raw_tris:
        a, b, c = remap[t[0]], remap[t[1]], remap[t[2]]
        if a != b and b != c and c != a:
            tris.append((a, b, c))
    if not tris:
        return [], [], False

    # 使われていない点を除く
    used = sorted({i for t in tris for i in t})
    new_no = {old: new for new, old in enumerate(used)}
    points = [points[i] for i in used]
    tris = [(new_no[a], new_no[b], new_no[c]) for a, b, c in tris]

    # すべての辺が、向きの逆な隣の面とちょうど1回ずつ接していれば閉じた立体
    edges = {}
    for a, b, c in tris:
        for e in ((a, b), (b, c), (c, a)):
            edges[e] = edges.get(e, 0) + 1
    closed = all(n == 1 and edges.get((b, a)) == 1 for (a, b), n in edges.items())

    if closed:
        ox, oy, oz = points[0]
        volume6 = 0.0
        for t in tris:
            (ax, ay, az), (bx, by, bz), (cx, cy, cz) = (
                (points[i][0] - ox, points[i][1] - oy, points[i][2] - oz) for i in t
            )
            volume6 += (
                ax * (by * cz - bz * cy) + ay * (bz * cx - bx * cz) + az * (bx * cy - by * cx)
            )
        if volume6 < 0:
            tris = [(a, c, b) for a, b, c in tris]
    return points, tris, closed


# ----------------------------------------------------------------------
# IFC4 の組み立て
# ----------------------------------------------------------------------
def build_ifc(elements, project_name, project_uuid, in_meters, file_name):
    """
    elements: [(名前, 識別用の文字列, 点[mm], 三角形, 閉じた立体か), ...]
    IDは文書と要素から決めるため、同じ要素を出力し直しても変わらず、別の要素とは重複しない。
    """
    scale = 0.001 if in_meters else 1.0
    w = IfcWriter()

    def _guid(key):
        return f"'{ifc_guid(uuid.uuid5(project_uuid, key))}'"

    person = w.add("IFCPERSON", "$", "$", "'User'", "$", "$", "$", "$", "$")
    org = w.add("IFCORGANIZATION", "$", "'ClickFactory'", "$", "$", "$")
    owner_user = w.add("IFCPERSONANDORGANIZATION", person, org, "$")
    app = w.add("IFCAPPLICATION", org, "'1.0'", "'ClickFactory Workbench for FreeCAD'", "'ClickFactory'")
    owner = w.add("IFCOWNERHISTORY", owner_user, app, "$", "$", "$", "$", "$", str(int(time.time())))

    units = ",".join((
        w.add("IFCSIUNIT", "*", ".LENGTHUNIT.", "$" if in_meters else ".MILLI.", ".METRE."),
        w.add("IFCSIUNIT", "*", ".AREAUNIT.", "$", ".SQUARE_METRE."),
        w.add("IFCSIUNIT", "*", ".VOLUMEUNIT.", "$", ".CUBIC_METRE."),
        w.add("IFCSIUNIT", "*", ".PLANEANGLEUNIT.", "$", ".RADIAN."),
    ))
    unit_assignment = w.add("IFCUNITASSIGNMENT", f"({units})")

    world = w.add("IFCAXIS2PLACEMENT3D", w.point(0, 0, 0), "$", "$")
    context = w.add("IFCGEOMETRICREPRESENTATIONCONTEXT", "$", "'Model'", "3", "1.E-05", world, "$")

    project = w.add(
        "IFCPROJECT", _guid("project"), owner, ifc_text(project_name),
        "$", "$", "$", "$", f"({context})", unit_assignment
    )
    site_place = w.local_placement(None, (0, 0, 0))
    site = w.add(
        "IFCSITE", _guid("site"), owner, "'Site'", "$", "$", site_place, "$", "$",
        ".ELEMENT.", "$", "$", "$", "$", "$"
    )
    building_place = w.local_placement(site_place, (0, 0, 0))
    building = w.add(
        "IFCBUILDING", _guid("building"), owner, "'Building'", "$", "$", building_place, "$", "$",
        ".ELEMENT.", "$", "$", "$"
    )
    w.add("IFCRELAGGREGATES", _guid("rel-project-site"), owner, "$", "$", project, f"({site})")
    w.add("IFCRELAGGREGATES", _guid("rel-site-building"), owner, "$", "$", site, f"({building})")

    proxies = []
    for name, key, points, tris, closed in elements:
        # 測量座標のような大きな値でも形が崩れないよう、要素ごとに原点を置く
        origin = tuple(float(int(min(p[i] for p in points) // 1000) * 1000) for i in range(3))
        coords = ",".join(
            "(" + ",".join(_real((p[i] - origin[i]) * scale) for i in range(3)) + ")"
            for p in points
        )
        faces = ",".join(f"({a + 1},{b + 1},{c + 1})" for a, b, c in tris)

        point_list = w.add("IFCCARTESIANPOINTLIST3D", f"({coords})")
        face_set = w.add(
            "IFCTRIANGULATEDFACESET", point_list, "$", ".T." if closed else ".F.", f"({faces})", "$"
        )
        body = w.add("IFCSHAPEREPRESENTATION", context, "'Body'", "'Tessellation'", f"({face_set})")
        product_shape = w.add("IFCPRODUCTDEFINITIONSHAPE", "$", "$", f"({body})")
        place = w.local_placement(building_place, tuple(v * scale for v in origin))
        proxies.append(w.add(
            "IFCBUILDINGELEMENTPROXY", _guid("element:" + key), owner, ifc_text(name),
            "$", "$", place, product_shape, "$", "$"
        ))
    # 同じ文書から別の要素を出力したファイルとも重ならないよう、要素の組み合わせからIDを決める
    rel_key = "rel-contained:" + "|".join(e[1] for e in elements)
    w.add(
        "IFCRELCONTAINEDINSPATIALSTRUCTURE", _guid(rel_key), owner, "$", "$",
        f"({','.join(proxies)})", building
    )

    now = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    header = [
        "ISO-10303-21;",
        "HEADER;",
        "FILE_DESCRIPTION(('ViewDefinition [ReferenceView_V1.2]'),'2;1');",
        f"FILE_NAME({ifc_text(file_name)},'{now}',('User'),('ClickFactory'),"
        "'ClickFactory IFC Exporter','FreeCAD','');",
        "FILE_SCHEMA(('IFC4'));",
        "ENDSEC;",
        "DATA;",
    ]
    return "\n".join(header + w.lines + ["ENDSEC;", "END-ISO-10303-21;"]) + "\n"


# ----------------------------------------------------------------------
# コマンド本体
# ----------------------------------------------------------------------
class Tool_ExportIFC:
    def GetResources(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        icon_path = os.path.join(base_dir, "icons", "ifc.png").replace('\\', '/')
        return {
            'Pixmap': icon_path if os.path.exists(icon_path) else "",
            'MenuText': "IFCエクスポート",
            'ToolTip': "選択した3D構造物（ボックスカルバート等）をBIM/CIM標準IFCフォーマットで出力します"
        }

    def Activated(self):
        lang = get_language()
        is_en = (lang == "English")
        sel = FreeCADGui.Selection.getSelection()

        if not sel:
            QtWidgets.QMessageBox.warning(
                None,
                translate_text("選択エラー", lang),
                translate_text("出力対象となる3D構造物（ボックスカルバート等）をツリーまたは画面上から選択してください。", lang)
            )
            return

        objects, ignored = collect_objects(sel)
        if not objects:
            QtWidgets.QMessageBox.warning(
                None,
                translate_text("エラー", lang),
                translate_text("有効な3D形状データを抽出できませんでした。", lang)
            )
            return

        # 1. 単位の選択
        scale_options = (
            ["Meters (recommended)", "Millimeters"]
            if is_en
            else ["メートル (推奨)", "ミリメートル"]
        )
        scale_choice, ok = TranslatedInputDialog.getItem(
            None,
            "出力単位の確認",
            "IFCの標準単位系を選択してください。",
            scale_options,
            0, False
        )
        if not ok or not scale_choice:
            return
        in_meters = (scale_choice != scale_options[1])

        # 2. 保存先の選択
        file_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            None,
            "Save IFC File" if is_en else "IFCファイルの保存",
            f"{objects[0].Name}_BIM.ifc",
            "IFC Files (*.ifc);;All Files (*)"
        )
        if not file_path:
            return
        if not os.path.splitext(file_path)[1]:
            file_path += ".ifc"

        # 3. 形状の抽出と書き出し
        try:
            with Progress.ProgressManager() as bar:
                bar.start(
                    title=translate_text("IFC出力処理中", lang),
                    initial_text=translate_text("3DモデルからIFC要素を構築中...", lang)
                )
                elements = []
                n_points = n_faces = n_open = 0
                for i, obj in enumerate(objects):
                    bar.update(
                        5 + int(75 * i / len(objects)),
                        translate_text("3Dポリゴンメッシュを抽出中...", lang)
                    )
                    points, tris, closed = get_triangles(obj)
                    if not tris:
                        ignored.append(obj.Label)
                        continue
                    key = f"{obj.Document.Name}/{obj.Name}"
                    elements.append((obj.Label, key, points, tris, closed))
                    n_points += len(points)
                    n_faces += len(tris)
                    n_open += 0 if closed else 1
                if not elements:
                    raise ValueError(
                        "No valid 3D geometry was found." if is_en
                        else "有効な3D形状データを抽出できませんでした。"
                    )

                bar.update(85, translate_text("IFC4フォーマットを生成中...", lang))
                doc = objects[0].Document
                # 文書固有のIDをもとにする（取得できない場合は毎回新しいIDを使う）
                try:
                    project_uuid = uuid.UUID(str(doc.Uid))
                except (AttributeError, ValueError):
                    project_uuid = uuid.uuid4()
                text = build_ifc(
                    elements, doc.Label or "FreeCAD Project", project_uuid,
                    in_meters, os.path.basename(file_path)
                )

                bar.update(95, translate_text("ファイル書き出し中...", lang))
                with open(file_path, "w", encoding="ascii", newline="\n") as f:
                    f.write(text)
                bar.update(100, translate_text("完了！", lang))
        except Exception as e:
            FreeCAD.Console.PrintError(f"IFC export error: {e}\n")
            QtWidgets.QMessageBox.critical(
                None,
                "Error" if is_en else "エラー",
                f"An error occurred during export:\n{e}" if is_en
                else f"出力中にエラーが発生しました:\n{e}"
            )
            return

        if is_en:
            title = "IFC Export Completed"
            lines = [
                "Successfully exported the IFC4 file.", "",
                f"・File: {file_path}",
                f"・Unit: {'m' if in_meters else 'mm'}",
                f"・Elements: {len(elements)}",
                f"・Points: {n_points:,} / Faces: {n_faces:,}",
            ]
            if n_open:
                lines.append(f"* {n_open} element(s) are open surfaces, so they have no volume in BIM software.")
            if ignored:
                lines.append(f"* Not exported (no 3D geometry): {', '.join(ignored)}")
        else:
            title = "IFC出力完了"
            lines = [
                "IFC4ファイルの出力が完了しました。", "",
                f"・保存先: {file_path}",
                f"・単位: {'メートル' if in_meters else 'ミリメートル'}",
                f"・要素数: {len(elements)}",
                f"・総頂点数: {n_points:,} / 総ポリゴン数: {n_faces:,}",
            ]
            if n_open:
                lines.append(f"※{n_open} 個の要素は閉じていない面のため、BIMソフトでは体積が計算されません。")
            if ignored:
                lines.append(f"※3D形状がないため出力していないもの: {'、'.join(ignored)}")
        QtWidgets.QMessageBox.information(None, title, "\n".join(lines))


FreeCADGui.addCommand('Construction_ExportIFC', Tool_ExportIFC())

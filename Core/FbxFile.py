# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/FbxFile.py
"""動かない形を FBX（バイナリ 7.4）で書く（FreeCAD を使わない計算だけ）

座標は y が上・正面が +z で受け取る。長さの単位は、fbx() の unit で書き込む。
"""
import struct
import zlib

import numpy as np

VERSION = 7400
_NULL = b"\0" * 13
# 作成日時・ファイルの番号・末尾の印は、決まった組み合わせでないと壊れたファイルと見なされる
_TIME = "1970-01-01 10:00:00:000"
_FILE_ID = bytes.fromhex("28b32aebb624ccc2bfc8b02aa92bfcf1")
_FOOT_ID = bytes.fromhex("fabcab09d0c8d466b176fb831cf7267e")
_FOOT_END = bytes.fromhex("f85a8c6adef5d97eece90ce3758f290b")


class Node:
    def __init__(self, name, *values, children=()):
        self.name, self.values, self.children = name.encode("ascii"), values, list(children)

    def size(self):
        self.data = b"".join(_value(v) for v in self.values)
        self.length = 13 + len(self.name) + len(self.data)
        if self.children:
            self.length += sum(c.size() for c in self.children) + len(_NULL)
        return self.length

    def write(self, out, start):
        end = start + self.length
        out.append(struct.pack("<IIIB", end, len(self.values), len(self.data), len(self.name)) + self.name + self.data)
        at = start + 13 + len(self.name) + len(self.data)
        for c in self.children:
            c.write(out, at)
            at += c.length
        if self.children:
            out.append(_NULL)


class Long(int):
    """64 ビットの整数（物の番号に使う）"""


def _value(v):
    if isinstance(v, bool):
        return b"C" + struct.pack("<B", v)
    if isinstance(v, Long):
        return b"L" + struct.pack("<q", v)
    if isinstance(v, int):
        return b"I" + struct.pack("<i", v)
    if isinstance(v, float):
        return b"D" + struct.pack("<d", v)
    if isinstance(v, str):
        data = v.encode("utf-8")
        return b"S" + struct.pack("<I", len(data)) + data
    if isinstance(v, bytes):
        return b"R" + struct.pack("<I", len(v)) + v
    code, kind = (b"d", "<f8") if v.dtype.kind == "f" else (b"i", "<i4")
    raw = np.ascontiguousarray(v, dtype=kind).tobytes()
    data, way = (zlib.compress(raw, 6), 1) if len(raw) > 128 else (raw, 0)
    return code + struct.pack("<III", v.size, way, len(data)) + data


def _p(name, kind, label, flag, *values):
    return Node("P", name, kind, label, flag, *values)


def _props(*rows):
    return Node("Properties70", children=rows)


def _color(name, r, g, b):
    return _p(name, "Color", "", "A", float(r), float(g), float(b))


class Mesh:
    """1つの形。uv は点の並び、uv_index は三角形の角ごとの番号。material が空なら材質を付けない。
    second は、2つ目の材質（名前, 三角形ごとの 0 か 1）。smooth は、三角形ごとのなめらかさの組"""

    def __init__(self, name, points, normals, triangles, uv, uv_index, material="", second=None, smooth=None):
        self.name, self.points, self.normals, self.triangles = name, points, normals, triangles
        self.uv, self.uv_index, self.material, self.second, self.smooth = uv, uv_index, material, second, smooth


def _geometry(ident, m):
    index = np.asarray(m.triangles, dtype=np.int64).copy()
    corner = np.asarray(m.normals, dtype=float)[index].reshape(-1)
    index[:, 2] = -index[:, 2] - 1                  # 面の最後の角は、反転して 1 を引く決まり
    rows = [Node("Properties70"), Node("GeometryVersion", 124),
            Node("Vertices", np.asarray(m.points, dtype=float).reshape(-1)),
            Node("PolygonVertexIndex", index.reshape(-1)),
            Node("LayerElementNormal", 0, children=[
                Node("Version", 101), Node("Name", ""), Node("MappingInformationType", "ByPolygonVertex"),
                Node("ReferenceInformationType", "Direct"), Node("Normals", corner)]),
            Node("LayerElementUV", 0, children=[
                Node("Version", 101), Node("Name", "UVMap"), Node("MappingInformationType", "ByPolygonVertex"),
                Node("ReferenceInformationType", "IndexToDirect"), Node("UV", np.asarray(m.uv, dtype=float).reshape(-1)),
                Node("UVIndex", np.asarray(m.uv_index, dtype=np.int64).reshape(-1))])]
    layers = ["LayerElementNormal", "LayerElementUV"]
    if m.smooth is not None:
        rows.append(Node("LayerElementSmoothing", 0, children=[
            Node("Version", 102), Node("Name", ""), Node("MappingInformationType", "ByPolygon"),
            Node("ReferenceInformationType", "Direct"), Node("Smoothing", np.asarray(m.smooth, dtype=np.int64))]))
        layers.append("LayerElementSmoothing")
    if m.material:
        which = np.zeros(1, dtype=np.int64) if m.second is None else np.asarray(m.second[1], dtype=np.int64)
        rows.append(Node("LayerElementMaterial", 0, children=[
            Node("Version", 101), Node("Name", ""),
            Node("MappingInformationType", "AllSame" if m.second is None else "ByPolygon"),
            Node("ReferenceInformationType", "IndexToDirect"), Node("Materials", which)]))
        layers.append("LayerElementMaterial")
    rows.append(Node("Layer", 0, children=[Node("Version", 100)] + [
        Node("LayerElement", children=[Node("Type", k), Node("TypedIndex", 0)]) for k in layers]))
    return Node("Geometry", Long(ident), f"{m.name}\0\1Geometry", "Mesh", children=rows)


def _model(ident, name):
    one, zero = 1.0, 0.0
    return Node("Model", ident, f"{name}\0\1Model", "Mesh", children=[
        Node("Version", 232),
        _props(_p("Lcl Translation", "Lcl Translation", "", "A", zero, zero, zero),
               _p("Lcl Rotation", "Lcl Rotation", "", "A", zero, zero, zero),
               _p("Lcl Scaling", "Lcl Scaling", "", "A", one, one, one),
               _p("DefaultAttributeIndex", "int", "Integer", "", 0), _p("InheritType", "enum", "", "", 1)),
        Node("MultiLayer", 0), Node("MultiTake", 0), Node("Shading", True), Node("Culling", "CullingOff")])


def _picture(name, file, data):
    """画像を中に入れる。戻り値: (物の一覧, つなぎ方, 画像の番号)"""
    video, texture = Long(2000001), Long(2000002)
    return [
        Node("Video", video, f"{name}\0\1Video", "Clip", children=[
            Node("Type", "Clip"), _props(_p("Path", "KString", "XRefUrl", "", file)), Node("UseMipMap", 0),
            Node("Filename", file), Node("RelativeFilename", file), Node("Content", data)]),
        Node("Texture", texture, f"{name}\0\1Texture", "", children=[
            Node("Type", "TextureVideoClip"), Node("Version", 202), Node("TextureName", f"{name}\0\1Texture"),
            _props(_p("UseMaterial", "bool", "", "", 1)), Node("Media", f"{name}\0\1Video"),
            Node("FileName", file), Node("RelativeFilename", file), Node("ModelUVTranslation", 0.0, 0.0),
            Node("ModelUVScaling", 1.0, 1.0), Node("Texture_Alpha_Source", "None"), Node("Cropping", 0, 0, 0, 0)]),
    ], [Node("C", "OO", video, texture)], texture


def fbx(mesh, others=(), unit=100.0, picture=None):
    """FBX の中身（bytes）。mesh が見える形、others は一緒に入れる形（当たり判定など）。
    unit は座標の 1 が何 cm か。picture は、色の画像 (名前, ファイル名, 中身)"""
    model, document = Long(1000002), Long(1000000)
    one, zero = 1.0, 0.0
    objects, links = [], []
    for i, m in enumerate([mesh] + list(others)):
        shape, body = Long(1000001 + 10 * i), Long(1000002 + 10 * i)
        objects += [_geometry(shape, m), _model(body, m.name)]
        links += [Node("C", "OO", body, Long(0)), Node("C", "OO", shape, body)]
    amount = 1 + len(others)
    kinds = [Node("ObjectType", "GlobalSettings", children=[Node("Count", 1)]),
             Node("ObjectType", "Geometry", children=[Node("Count", amount), Node("PropertyTemplate", "FbxMesh", children=[
                 _props(_color("Color", 0.8, 0.8, 0.8), _p("BBoxMin", "Vector3D", "Vector", "", zero, zero, zero),
                        _p("BBoxMax", "Vector3D", "Vector", "", zero, zero, zero),
                        _p("Primary Visibility", "bool", "", "", 1), _p("Casts Shadows", "bool", "", "", 1),
                        _p("Receive Shadows", "bool", "", "", 1))])]),
             Node("ObjectType", "Model", children=[Node("Count", amount), Node("PropertyTemplate", "FbxNode", children=[
                 _props(_p("RotationOrder", "enum", "", "", 0), _p("InheritType", "enum", "", "", 0),
                        _p("Lcl Translation", "Lcl Translation", "", "A", zero, zero, zero),
                        _p("Lcl Rotation", "Lcl Rotation", "", "A", zero, zero, zero),
                        _p("Lcl Scaling", "Lcl Scaling", "", "A", one, one, one),
                        _p("Visibility", "Visibility", "", "A", one),
                        _p("Visibility Inheritance", "Visibility Inheritance", "", "", 1))])])]
    names = [n for n in (mesh.material, mesh.second[0] if mesh.second else "") if n]
    for i, name in enumerate(names):
        material, clear = Long(1000003 + i), 0.35 if i else one
        objects.append(Node("Material", material, f"{name}\0\1Material", "", children=[
            Node("Version", 102), Node("ShadingModel", "Phong"), Node("MultiLayer", 0),
            _props(_color("DiffuseColor", 0.8, 0.8, 0.8), _color("AmbientColor", 0, 0, 0),
                   _color("EmissiveColor", 0, 0, 0), _p("Opacity", "double", "Number", "", clear))]))
        links.append(Node("C", "OO", material, model))
    if names:
        kinds.append(Node("ObjectType", "Material", children=[Node("Count", len(names)), Node(
            "PropertyTemplate", "FbxSurfacePhong", children=[
                _props(_p("ShadingModel", "KString", "", "", "Phong"), _p("MultiLayer", "bool", "", "", 0),
                       _color("DiffuseColor", 0.8, 0.8, 0.8), _p("DiffuseFactor", "Number", "", "A", one))])]))
    if names and picture:
        more, joints, texture = _picture(*picture)
        objects += more
        links += joints + [Node("C", "OP", texture, Long(1000003 + i), "DiffuseColor") for i in range(len(names))]
        kinds += [Node("ObjectType", k, children=[Node("Count", 1)]) for k in ("Texture", "Video")]
    integer = lambda name, v: _p(name, "int", "Integer", "", v)
    top = [
        Node("FBXHeaderExtension", children=[
            Node("FBXHeaderVersion", 1003), Node("FBXVersion", VERSION), Node("EncryptionType", 0),
            Node("CreationTimeStamp", children=[Node("Version", 1000)] + [Node(k, v) for k, v in (
                ("Year", 1970), ("Month", 1), ("Day", 1), ("Hour", 10), ("Minute", 0), ("Second", 0), ("Millisecond", 0))]),
            Node("Creator", "ClickFactory Workbench for FreeCAD")]),
        Node("FileId", _FILE_ID), Node("CreationTime", _TIME), Node("Creator", "ClickFactory Workbench for FreeCAD"),
        Node("GlobalSettings", children=[Node("Version", 1000), _props(
            integer("UpAxis", 1), integer("UpAxisSign", 1), integer("FrontAxis", 2), integer("FrontAxisSign", 1),
            integer("CoordAxis", 0), integer("CoordAxisSign", 1), integer("OriginalUpAxis", -1),
            integer("OriginalUpAxisSign", 1), _p("UnitScaleFactor", "double", "Number", "", float(unit)),
            _p("OriginalUnitScaleFactor", "double", "Number", "", 1.0))]),
        Node("Documents", children=[Node("Count", 1), Node("Document", document, "Scene", "Scene", children=[
            _props(_p("SourceObject", "object", "", ""), _p("ActiveAnimStackName", "KString", "", "", "")),
            Node("RootNode", Long(0))])]),
        Node("References"),
        Node("Definitions", children=[Node("Version", 100), Node("Count", len(kinds))] + kinds),
        Node("Objects", children=objects), Node("Connections", children=links),
        Node("Takes", children=[Node("Current", "")])]
    out = [b"Kaydara FBX Binary  \0\x1a\0" + struct.pack("<I", VERSION)]
    at = 27
    for node in top:
        node.size()
        node.write(out, at)
        at += node.length
    out.append(_NULL + _FOOT_ID + b"\0" * 4)
    at += len(_NULL) + 20
    out.append(b"\0" * (16 - at % 16) + struct.pack("<I", VERSION) + b"\0" * 120 + _FOOT_END)
    return b"".join(out)

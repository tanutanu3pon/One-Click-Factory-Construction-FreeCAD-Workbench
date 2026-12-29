# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/VRMImport.py
"""VRM（0.x / 1.0）・GLB・VRoid の 3D プリント用データ（.fvp）を読む（FreeCAD を使わない計算だけ）

結果は FreeCAD の向き（z が上、正面が手前 = -y）の mm。
"""
import json
import struct
import zipfile

import numpy as np

_TYPES = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
MAX_TRIANGLES = 400000

# VRoid の材質の名前に入っている文字と、部品の名前。上から順に調べる
PARTS = (
    ("FaceMouth", "口", "Mouth"), ("EyeIris", "瞳", "Iris"), ("EyeHighlight", "瞳の光", "Eye Highlight"),
    ("EyeWhite", "白目", "Eye White"), ("EyeExtra", "目の飾り", "Eye Extra"), ("FaceBrow", "眉", "Brows"),
    ("FaceEyelash", "まつ毛", "Eyelashes"), ("FaceEyeline", "アイライン", "Eyeline"), ("_Face_", "顔", "Face"),
    ("_Body_", "体", "Body"), ("HairBack", "髪", "Hair"), ("_Hair", "髪", "Hair"),
    ("Tops", "上着", "Tops"), ("Bottoms", "ボトムス", "Bottoms"), ("Onepiece", "ワンピース", "One-piece"),
    ("Shoes", "靴", "Shoes"), ("Accessory", "アクセサリー", "Accessory"), ("CLOTH", "服", "Clothes"),
)


class UserError(Exception):
    """利用者に理由を伝えられる失敗。reason は "vroid" / "format" / "compressed" / "empty" """

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class Piece:
    """1つの部品。points (n, 3)、triangles (m, 3)、colors (m, 3) は 0〜1"""

    def __init__(self, ja, en, points, triangles, colors):
        self.ja, self.en, self.points, self.triangles, self.colors = ja, en, points, triangles, colors


# ---------------------------------------------------------------- ファイル
def open_file(path):
    """ファイルを読む。戻り値: [(名前, Model), ...]。.fvp には、全身用と顔用のポーズが入っている"""
    with open(path, "rb") as f:
        head = f.read(4)
    if head == b"glTF":
        with open(path, "rb") as f:
            return [("", Model(f.read()))]
    if path.lower().endswith(".vroid"):
        raise UserError("vroid")
    if zipfile.is_zipfile(path):
        found, face = [], {}
        with zipfile.ZipFile(path) as z:
            meta = next((n for n in z.namelist() if n.replace("\\", "/").endswith("/meta.json")), None)
            if meta:                            # 表情（まばたき・口の形など、0〜100）
                face = json.loads(z.read(meta).decode("utf-8-sig")).get("blendshape_value") or {}
            for info in z.infolist():
                if info.filename.lower().endswith(".vrm") and info.file_size < 1 << 30:
                    name = info.filename.replace("\\", "/").rsplit("/", 1)[-1][:-4]
                    found.append((name, Model(z.read(info), face)))
        if found:
            return sorted(found, key=lambda x: x[0] != "body")
    raise UserError("format")


class Model:
    def __init__(self, data, face=None):
        self.face = face or {}
        if data[:4] != b"glTF" or struct.unpack_from("<I", data, 4)[0] != 2:
            raise UserError("format")
        self.json, self.bin, at = None, b"", 12
        while at + 8 <= len(data):
            size, kind = struct.unpack_from("<II", data, at)
            if kind == 0x4E4F534A:
                self.json = json.loads(data[at + 8:at + 8 + size].decode("utf-8"))
            elif kind == 0x004E4942 and not self.bin:
                self.bin = data[at + 8:at + 8 + size]
            at += 8 + size
        if self.json is None:
            raise UserError("format")
        used = set(self.json.get("extensionsRequired", []))
        if used & {"KHR_draco_mesh_compression", "EXT_meshopt_compression", "KHR_texture_basisu"}:
            raise UserError("compressed")
        ext = self.json.get("extensions", {})
        self.vrm1, self.vrm0 = ext.get("VRMC_vrm"), ext.get("VRM")
        self._images = {}

    # ---- 作者と利用条件
    def about(self):
        """[(項目の番号, 値), ...]。項目: 0 名前, 1 作者, 2 使える人, 3 商用利用, 4 改変, 5 再配布, 6 ライセンス"""
        if self.vrm1:
            m = self.vrm1.get("meta", {})
            rows = [(0, m.get("name")), (1, ", ".join(m.get("authors", []))), (2, m.get("avatarPermission")),
                    (3, m.get("commercialUsage")), (4, m.get("modification")),
                    (5, m.get("allowRedistribution")), (6, m.get("licenseUrl"))]
        elif self.vrm0:
            m = self.vrm0.get("meta", {})
            rows = [(0, m.get("title")), (1, m.get("author")), (2, m.get("allowedUserName")),
                    (3, m.get("commercialUssageName")), (6, m.get("licenseName")), (6, m.get("otherLicenseUrl"))]
        else:
            rows = [(1, self.json.get("asset", {}).get("copyright"))]
        return [(k, str(v)) for k, v in rows if v not in (None, "")]

    def thumbnail(self):
        """見本の画像の中身（なければ None）"""
        number = None
        if self.vrm1:
            number = self.vrm1.get("meta", {}).get("thumbnailImage")
        elif self.vrm0:
            texture = self.vrm0.get("meta", {}).get("texture")
            if texture is not None and 0 <= texture < len(self.json.get("textures", [])):
                number = self.json["textures"][texture].get("source")
        return None if number is None else self._image_bytes(number)

    # ---- 数の並びを取り出す
    def _view(self, number):
        view = self.json["bufferViews"][number]
        start = view.get("byteOffset", 0)
        return self.bin[start:start + view["byteLength"]], view.get("byteStride")

    def _raw(self, view, offset, kind, width, count):
        data, stride = self._view(view)
        kind = np.dtype(_TYPES[kind]).newbyteorder("<")
        row = kind.itemsize * width
        if not stride or stride == row:
            return np.frombuffer(data, kind, count * width, offset).reshape(count, width)
        return np.ndarray((count, width), kind, data, offset, (stride, kind.itemsize)).copy()

    def accessor(self, number):
        a = self.json["accessors"][number]
        width, count, kind = _WIDTH[a["type"]], a["count"], a["componentType"]
        if "bufferView" in a:
            out = self._raw(a["bufferView"], a.get("byteOffset", 0), kind, width, count)
        else:
            out = np.zeros((count, width), _TYPES[kind])
        if "sparse" in a:
            s = a["sparse"]
            where = self._raw(s["indices"]["bufferView"], s["indices"].get("byteOffset", 0),
                              s["indices"]["componentType"], 1, s["count"]).ravel()
            out = out.copy()
            out[where] = self._raw(s["values"]["bufferView"], s["values"].get("byteOffset", 0), kind, width, s["count"])
        if a.get("normalized") and kind != 5126:
            out = np.maximum(out / float(np.iinfo(_TYPES[kind]).max), -1.0)
        return out

    def _image_bytes(self, number):
        image = self.json["images"][number]
        return bytes(self._view(image["bufferView"])[0]) if "bufferView" in image else None

    def image(self, number, decode):
        if number not in self._images:
            data = self._image_bytes(number)
            self._images[number] = decode(data) if data else None
        return self._images[number]

    # ---- 骨の位置
    def _places(self):
        """物の座標から全体の座標への行列（4×4）の一覧"""
        nodes = self.json.get("nodes", [])
        out = np.tile(np.eye(4), (len(nodes), 1, 1))
        children = {c for n in nodes for c in n.get("children", [])}
        todo = [(i, np.eye(4)) for i in range(len(nodes)) if i not in children]
        while todo:
            i, parent = todo.pop()
            n = nodes[i]
            if "matrix" in n:
                m = np.array(n["matrix"], dtype=float).reshape(4, 4).T
            else:
                x, y, z, w = n.get("rotation", (0, 0, 0, 1))
                m = np.eye(4)
                m[:3, :3] = np.array([
                    [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                    [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                    [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
                ]) * np.array(n.get("scale", (1, 1, 1)))
                m[:3, 3] = n.get("translation", (0, 0, 0))
            out[i] = parent @ m
            todo += [(c, out[i]) for c in n.get("children", [])]
        return out

    # ---- 形
    def surfaces(self):
        """[(材質の番号, 点, 三角形, 模様の座標), ...]。ポーズを付けた後の、glTF の座標（m、y が上）"""
        places, found = self._places(), []
        for number, node in enumerate(self.json.get("nodes", [])):
            if "mesh" not in node:
                continue
            mesh = self.json["meshes"][node["mesh"]]
            weights = node.get("weights") or mesh.get("weights") or []
            joints = None
            if "skin" in node:
                skin = self.json["skins"][node["skin"]]
                joints = places[skin["joints"]]
                if "inverseBindMatrices" in skin:
                    back = self.accessor(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
                    joints = joints @ back
            for p in mesh["primitives"]:
                if p.get("mode", 4) != 4 or "POSITION" not in p["attributes"]:
                    continue
                attributes = p["attributes"]
                names = (mesh.get("extras") or {}).get("targetNames") or (p.get("extras") or {}).get("targetNames") or []
                if self.face and names:
                    weights = [float(self.face.get(n, 0)) / 100.0 for n in names]
                index = (self.accessor(p["indices"]).ravel().astype(np.int64) if "indices" in p
                         else np.arange(self.json["accessors"][attributes["POSITION"]]["count"]))
                index = index[:len(index) // 3 * 3]
                used, index = np.unique(index, return_inverse=True)
                points = self.accessor(attributes["POSITION"])[used].astype(float)
                for weight, target in zip(weights, p.get("targets", [])):
                    if weight and "POSITION" in target:
                        points = points + weight * self.accessor(target["POSITION"])[used]
                points = np.concatenate([points, np.ones((len(points), 1))], 1)
                if joints is not None and "JOINTS_0" in attributes:
                    moved = np.zeros((len(points), 4))
                    total = np.zeros((len(points), 1))
                    for k in range(2):
                        if f"JOINTS_{k}" not in attributes:
                            break
                        j = self.accessor(attributes[f"JOINTS_{k}"])[used].astype(np.int64)
                        w = self.accessor(attributes[f"WEIGHTS_{k}"])[used].astype(float)
                        for c in range(4):
                            moved += w[:, c:c + 1] * np.einsum("nij,nj->ni", joints[j[:, c]], points)
                        total += w.sum(1, keepdims=True)
                    points = moved / np.maximum(total, 1e-9)
                else:
                    points = points @ places[number].T
                uv = {k: self.accessor(v)[used].astype(float) for k, v in attributes.items() if k.startswith("TEXCOORD_")}
                found.append((p.get("material"), points[:, :3], index.reshape(-1, 3), uv))
        return found

    # ---- 色
    def _paint(self, number, decode):
        """材質の (色, 不透明度を調べるか, その境目, 画像, 使う座標の名前, 座標の変換)"""
        m = self.json["materials"][number] if number is not None else {}
        pbr = m.get("pbrMetallicRoughness", {})
        factor = np.array(pbr.get("baseColorFactor", (1, 1, 1, 1)), dtype=float)
        factor[:3] = np.where(factor[:3] <= 0.0031308, factor[:3] * 12.92, 1.055 * np.maximum(factor[:3], 1e-9) ** (1 / 2.4) - 0.055)
        mode = m.get("alphaMode", "OPAQUE")
        cut = m.get("alphaCutoff", 0.5) if mode == "MASK" else 0.5
        info = pbr.get("baseColorTexture")
        if info is None:
            return factor, mode != "OPAQUE", cut, None, None, None
        change = info.get("extensions", {}).get("KHR_texture_transform", {})
        name = f"TEXCOORD_{change.get('texCoord', info.get('texCoord', 0))}"
        source = self.json["textures"][info["index"]].get("source")
        image = None if source is None else self.image(source, decode)
        return factor, mode != "OPAQUE", cut, image, name, change

    def pieces(self, decode, height=None, detail=0, together=False, step=None):
        """部品の一覧。decode は画像の中身を (縦, 横, 4) の配列にする関数。
        height (mm) を指定すると、その高さに合わせる。detail 0〜2 は模様の細かさ"""
        surfaces = self.surfaces()
        if not surfaces:
            raise UserError("empty")
        groups, spent = {}, sum(len(s[2]) for s in surfaces)
        for done, (material, points, index, uvs) in enumerate(surfaces):
            factor, clear, cut, image, name, change = self._paint(material, decode)
            corners = points[index]                         # (三角形, 3, 3)
            uv = uvs[name][index] if name in uvs else None
            if uv is not None and change:
                turn = change.get("rotation", 0.0)
                uv = uv * np.array(change.get("scale", (1, 1)))
                uv = np.stack([np.cos(turn) * uv[..., 0] + np.sin(turn) * uv[..., 1],
                               -np.sin(turn) * uv[..., 0] + np.cos(turn) * uv[..., 1]], -1)
                uv = uv + np.array(change.get("offset", (0, 0)))
            out_points, out_colors = [], []
            for level in range(detail + 1):
                color, alpha, rough = _look(uv, image, factor, len(corners))
                split = np.zeros(len(corners), dtype=bool)
                if level < detail and uv is not None:       # 模様が変わる所だけ、三角形を細かくする
                    room = max(MAX_TRIANGLES - spent, 0) // 3
                    want = np.nonzero(rough > 0.045)[0]
                    split[want[np.argsort(-rough[want], kind="stable")][:room]] = True
                    spent += 3 * int(split.sum())
                keep = ~split & ((alpha >= cut) if clear else True)
                out_points.append(corners[keep])
                out_colors.append(color[keep])
                if not split.any():
                    break
                corners, uv = _quarter(corners[split]), _quarter(uv[split])
            title = str(self.json["materials"][material].get("name", "")) if material is not None else ""
            label = next(((ja, en) for key, ja, en in PARTS if key in title),
                         (title or "形", title or "Shape"))
            if together:
                label = ("キャラクター", "Character")
            groups.setdefault(label, []).append((np.concatenate(out_points), np.concatenate(out_colors)))
            if step:
                step((done + 1) / len(surfaces))

        every = np.concatenate([t for g in groups.values() for t, _ in g])
        if not len(every):
            raise UserError("empty")
        low, high = every.min((0, 1)), every.max((0, 1))
        scale = 1000.0 if not height else height / max(high[1] - low[1], 1e-9)
        # VRM 0.x の正面は -z、VRM 1.0 と普通の glTF の正面は +z
        front = np.array([[-1, 0, 0], [0, 0, 1], [0, 1, 0]] if self.vrm0 and not self.vrm1 else
                         [[1, 0, 0], [0, 0, -1], [0, 1, 0]], dtype=float)
        ground = np.array([0, low[1], 0])
        result = []
        for (ja, en), items in groups.items():
            points, triangles, colors = _weld((np.concatenate([t for t, _ in items]) - ground) @ front.T * scale,
                                              np.concatenate([c for _, c in items]))
            if len(triangles):
                result.append(Piece(ja, en, points, triangles, colors))
        return result


_SPOTS = np.array([(1, 1, 1), (4, 1, 1), (1, 4, 1), (1, 1, 4), (2, 2, 1), (2, 1, 2), (1, 2, 2)], dtype=float)
_SPOTS /= _SPOTS.sum(1, keepdims=True)


def _look(uv, image, factor, count):
    """三角形ごとの (色, 不透明度, 模様の変わり具合)"""
    if uv is None or image is None:
        return np.tile(np.clip(factor[:3], 0, 1), (count, 1)), np.full(count, factor[3]), np.zeros(count)
    at = np.einsum("sk,tkc->tsc", _SPOTS, uv)
    h, w = image.shape[:2]
    x = np.floor((at[..., 0] % 1.0) * w).astype(np.int64) % w
    y = np.floor((at[..., 1] % 1.0) * h).astype(np.int64) % h
    seen = image[y, x].astype(float) / 255.0
    alpha = seen[..., 3]
    weight = np.maximum(alpha, 1e-3)[..., None]
    color = (seen[..., :3] * weight).sum(1) / weight.sum(1)     # 透明な所の色は混ぜない
    rough = np.maximum((np.abs(seen[..., :3] - color[:, None]) * weight).max((1, 2)), alpha.max(1) - alpha.min(1))
    return np.clip(color * factor[:3], 0, 1), alpha.mean(1) * factor[3], rough


def _quarter(t):
    """三角形を4つに分ける"""
    a, b, c = t[:, 0], t[:, 1], t[:, 2]
    ab, bc, ca = (a + b) / 2, (b + c) / 2, (c + a) / 2
    return np.concatenate([np.stack(s, 1) for s in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))])


def _weld(corners, colors):
    """同じ位置の点をつなぎ、つぶれた三角形と重なった三角形を除く"""
    size = max(float(np.ptp(corners, axis=(0, 1)).max()), 1e-9)
    _, first, index = np.unique(np.round(corners.reshape(-1, 3) / (size * 2e-6)).astype(np.int64),
                                axis=0, return_index=True, return_inverse=True)
    points = corners.reshape(-1, 3)[first]
    triangles = index.reshape(-1, 3)
    t = points[triangles]
    area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
    good = np.nonzero(area > (size * 1e-6) ** 2)[0]
    _, once = np.unique(np.sort(triangles[good], axis=1), axis=0, return_index=True)
    good = good[np.sort(once)]
    used, triangles = np.unique(triangles[good], return_inverse=True)
    return points[used], triangles.reshape(-1, 3), colors[good]

# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# Core/GameEngine.py
"""Unity・Godot・Unreal Engine 用のファイルを作る（FreeCAD を使わない計算だけ）

物は [(名前, [VRExport.Piece, ...]), ...] で受け取る。座標は VR 用と同じ（m、y が上、正面が +z）。
"""
import re

import Core.VRExport as VRExport

NONE, EXACT, SIMPLE, MOVING = range(4)          # 当たり判定: なし・形どおり・かんたん・物理で動く
GODOT = {NONE: "", EXACT: "-col", SIMPLE: "-convcol", MOVING: "-rigid"}


def clean_names(groups):
    """どのソフトでも使える、重ならない名前にする"""
    used, out = set(), []
    for label, pieces in groups:
        base = re.sub(r'[.:@/"%\\]+', "_", label).strip() or "Part"
        name, k = base, 2
        while name in used:
            name, k = f"{base}_{k}", k + 1
        used.add(name)
        out.append((name, pieces))
    return out


def godot_glb(groups, title, collision, double=False):
    """名前の最後に印を付けて、Godot に当たり判定を作らせる"""
    return VRExport.glb(None, title, [(name + GODOT[collision], p) for name, p in groups], double)


def unreal_glb(groups, title, double=False):
    return VRExport.glb(None, title, groups, double)


def unity_obj(groups, mtl_name):
    """戻り値: (OBJ, MTL, [(材質の名前, 金属感, なめらかさ), ...])。色が何種類あっても、1つの物は1つのままにする"""
    lines, mats, looks, known, used, base = [f"mtllib {mtl_name}"], [], [], {}, set(), 1
    for number, (label, pieces) in enumerate(groups, 1):
        pieces = [p for p in pieces if p.triangles]
        if not pieces:
            continue
        name = re.sub(r"[^A-Za-z0-9_-]+", "_", label).strip("_") if label.isascii() else ""
        name = name or f"Part_{number}"
        while name in used:
            name += f"_{number}"
        used.add(name)
        lines.append(f"o {name}")
        for p in pieces:
            lines += [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in p.positions]
        for p in pieces:
            lines += [f"vn {x:.4f} {y:.4f} {z:.4f}" for x, y, z in p.normals]
        lines.append("s 1")
        for p in pieces:
            m, key = p.material, p.material.key()
            if key not in known:
                known[key] = f"Material_{len(known) + 1}"
                looks.append((known[key], m.metallic, 1.0 - m.roughness))
                mats += [f"newmtl {known[key]}", "Kd {:.4f} {:.4f} {:.4f}".format(*m.color), "Ks 0.00 0.00 0.00",
                         f"Ns {(1 - m.roughness) * 500:.1f}", f"d {m.alpha:.3f}", "illum 2", ""]
            lines.append(f"usemtl {known[key]}")
            lines += ["f " + " ".join(f"{i + base}//{i + base}" for i in t) for t in p.triangles]
            base += len(p.positions)
    return "\n".join(lines) + "\n", "\n".join(mats) + "\n", looks


UNITY_SCRIPT = """// Made with ClickFactory for FreeCAD
// @@FILE@@ を読み込むときに、当たり判定と金属の見え方を付けます。Unity だけが使う設定用のファイルです。
// Adds colliders and the metal look when @@FILE@@ is imported. Used only inside the Unity Editor.
using UnityEditor;
using UnityEngine;

public class @@CLASS@@ : AssetPostprocessor
{
    static readonly bool Colliders = @@COLLIDERS@@;
    static readonly bool Convex = @@CONVEX@@;
    static readonly bool Moving = @@MOVING@@;
    static readonly string[] Names = { @@NAMES@@ };
    static readonly float[] Metallic = { @@METALLIC@@ };
    static readonly float[] Smoothness = { @@SMOOTHNESS@@ };

    void OnPostprocessModel(GameObject root)
    {
        if (!assetPath.EndsWith("/@@FILE@@")) return;
        foreach (var filter in root.GetComponentsInChildren<MeshFilter>())
        {
            if (Colliders)
            {
                var body = filter.GetComponent<MeshCollider>();
                if (body == null) body = filter.gameObject.AddComponent<MeshCollider>();
                body.sharedMesh = filter.sharedMesh;
                body.convex = Convex;
            }
            var renderer = filter.GetComponent<Renderer>();
            if (renderer == null) continue;
            foreach (var material in renderer.sharedMaterials)
            {
                if (material == null) continue;
                int i = System.Array.FindIndex(Names, n => material.name == n || material.name.EndsWith("-" + n));
                if (i < 0) continue;
                if (material.HasProperty("_Metallic")) material.SetFloat("_Metallic", Metallic[i]);
                if (material.HasProperty("_Smoothness")) material.SetFloat("_Smoothness", Smoothness[i]);
                if (material.HasProperty("_Glossiness")) material.SetFloat("_Glossiness", Smoothness[i]);
            }
        }
        if (Moving && root.GetComponent<Rigidbody>() == null) root.AddComponent<Rigidbody>();
    }
}
"""


def unity_script(file, collision, looks, mark):
    """mark は、ほかの書き出しと名前が重ならないための印（英数字）"""
    yes = lambda v: "true" if v else "false"
    numbers = lambda k: ", ".join(f"{row[k]:.3f}f" for row in looks)
    text = UNITY_SCRIPT
    for key, value in (("FILE", file), ("CLASS", f"ClickFactorySetup_{mark}"), ("COLLIDERS", yes(collision != NONE)),
                       ("CONVEX", yes(collision in (SIMPLE, MOVING))), ("MOVING", yes(collision == MOVING)),
                       ("NAMES", ", ".join(f'"{row[0]}"' for row in looks)), ("METALLIC", numbers(1)),
                       ("SMOOTHNESS", numbers(2))):
        text = text.replace(f"@@{key}@@", value)
    return text

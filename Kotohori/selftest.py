# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
"""自己診断。計算で答えの分かる形を実際に作り、体積を比べる。作った物は最後に捨てる。"""
import math
import os
import subprocess

import FreeCAD

from . import recipe, tools
from .lang import show, tr


def run_all(python_exe=None, server_py=None, session=None, connected=False):
    rows, before = [], FreeCAD.ActiveDocument
    doc = FreeCAD.newDocument("KOTOHORI_Test")

    def do(name, **args):
        answer = tools.run(name, args)
        if not answer["ok"]:
            raise RuntimeError(answer["error"])
        return answer["result"]

    def test(title, func):
        try:
            FreeCAD.setActiveDocument(doc.Name)
            got, want = func()
            ok = abs(got - want) <= max(0.01, abs(want) * 1e-4)
            rows.append((ok, title, tr(f"結果 {got:.2f}／正解 {want:.2f}", f"result {got:.2f} / expected {want:.2f}")))
        except Exception as e:
            rows.append((False, title, show(str(e))))

    pi = math.pi

    def coaster():
        do("create_primitive", kind="cylinder", radius=45, height=5, label="Base")
        do("create_primitive", kind="cylinder", radius=2.5, height=7, position=[26, 0, -1], label="Hole")
        do("repeat", object="Hole", mode="circular", count=12, label="Holes")
        r = do("combine", operation="cut", base="Base", tools=["Holes"], label="Coaster")
        return r["volume_mm3"], pi * 5 * (45 ** 2 - 12 * 2.5 ** 2)

    def edited():
        do("adjust_solid", object="Base", height=6)
        r = do("check_model", object="Coaster")
        return r["volume_mm3"], pi * 6 * (45 ** 2 - 12 * 2.5 ** 2)

    def undone():
        do("undo")
        r = do("check_model", object="Coaster")
        return r["volume_mm3"], pi * 5 * (45 ** 2 - 12 * 2.5 ** 2)

    def d_shaft():
        do("create_primitive", kind="cylinder", radius=3, height=10, label="Shaft")
        do("create_primitive", kind="box", length=10, width=10, height=12, position=[6.5, 0, -1], label="Flat")
        r = do("combine", operation="cut", base="Shaft", tools=["Flat"], label="D shaft")
        segment = 9 * math.acos(0.5) - 1.5 * math.sqrt(9 - 1.5 ** 2)
        return r["volume_mm3"], (pi * 9 - segment) * 10

    def adapter():
        r = do("create_revolution", label="Adapter", points=[
            [17.5, 0], [20, 0], [20, 30], [15, 50], [15, 80], [12.5, 80], [12.5, 50], [17.5, 30]])
        return r["volume_mm3"], pi * (93.75 * 30 + 81.25 * 20 + 68.75 * 30)

    def middle():
        do("create_primitive", kind="box", length=20, width=20, height=10, label="Plate")
        do("create_primitive", kind="cylinder", diameter=6, height=12, position=[0, 0, -1], label="Center hole")
        do("combine", operation="cut", base="Plate", tools=["Center hole"], label="Plate with hole")
        do("adjust_solid", object="Plate", length=30)
        r = do("check_model", object="Plate with hole")
        return r["volume_mm3"], 30 * 20 * 10 - pi * 9 * 10

    def rounded():
        do("create_primitive", kind="box", length=20, width=20, height=10, label="Box")
        r = do("round_edges", object="Box", style="fillet", size=3, edges="vertical", label="Rounded box")
        return r["volume_mm3"], 20 * 20 * 10 - (4 - pi) * 9 * 10

    def rim():
        do("create_primitive", kind="cylinder", radius=10, height=5, label="Disc")
        r = do("round_edges", object="Disc", style="chamfer", size=1, edges="top", label="Beveled disc")
        return r["volume_mm3"], pi * 100 * 4 + pi * (100 + 90 + 81) / 3

    def extruded():
        r = do("create_extrusion", points=[[0, 0], [30, 0], [30, 5], [5, 5], [5, 20], [0, 20]], height=8, label="L shape")
        return r["volume_mm3"], (150 + 75) * 8

    def button():
        obj = tools._find(doc, "Coaster")
        steps, ids = recipe.extract(doc, obj)
        rows = recipe.suggest(steps, ids[obj.Name])
        inputs, rules = recipe.rows_to_rules(rows)
        data, _notes = recipe.make(doc, obj, "SelfTest", inputs, rules, steps, ids[obj.Name])
        made = recipe.press(doc, data, {recipe.JA["diameter"]: 80, recipe.JA["height"]: 10})     # 穴の深さと位置も一緒に動くはず
        return made.Shape.Volume, pi * 10 * (40 ** 2 - 12 * 2.5 ** 2)

    def refused():
        count = len(doc.Objects)
        bad = tools.run("round_edges", {"object": "Box", "style": "fillet", "size": 50, "edges": "all"})
        return float(bad["ok"]) + abs(len(doc.Objects) - count), 0.0

    def picture():
        return float(len(do("look_at_model")["image_png"]) > 1000), 1.0

    try:
        for title, func in ((tr("円柱、並べる、切り取る（コースター）", "Cylinder, pattern and cut (coaster)"), coaster), (tr("あとから寸法を変える", "Change a size afterwards"), edited),
                            (tr("AIの操作を元に戻す", "Undo an AI action"), undone), (tr("Dカットの軸", "D-shaped shaft"), d_shaft),
                            (tr("断面を回す（変換アダプター）", "Revolve a profile (hose adapter)"), adapter), (tr("四角い板の中央に穴をあける", "Hole in the middle of a square plate"), middle), (tr("縦の角を丸める", "Round vertical corners"), rounded),
                            (tr("円の縁の面取り", "Bevel a round rim"), rim), (tr("輪郭の押し出し", "Extrude an outline"), extruded), (tr("ボタンにして、寸法を変えて作る", "Save as a button and rebuild with new sizes"), button),
                            (tr("無理な寸法を断り、残骸を残さない", "Refuse impossible sizes and leave nothing behind"), refused), (tr("画面の画像", "Image of the view"), picture)):
            test(title, func)
    finally:
        FreeCAD.closeDocument(doc.Name)
        if before is not None:
            FreeCAD.setActiveDocument(before.Name)

    if python_exe:
        title = tr("通訳プログラムの起動と接続", "Start and connect the helper program")
        if not connected:
            rows.append((False, title, tr("「AI連携を開始」を押してから、もう一度診断してください。", "Press \"Start link\" and run the test again.")))
        else:
            try:
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                p = subprocess.run([python_exe, server_py, session, "--check"], capture_output=True,
                                   timeout=30, creationflags=flags)
                ok = p.stdout.strip() == b"OK"
                rows.append((ok, title, tr("つながりました", "Connected") if ok else p.stderr.decode("utf-8", "replace")[-300:] or tr("応答なし", "No answer")))
            except Exception as e:
                rows.append((False, title, tr(f"{os.path.basename(python_exe)} を起動できません: {e}",
                    f"{os.path.basename(python_exe)} could not be started: {e}")))
    return rows

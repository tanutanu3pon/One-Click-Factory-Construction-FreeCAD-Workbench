# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# translations/make_template.py
"""新しい言語の辞書を作る。FreeCAD がなくても動く

    python translations/make_template.py de

translations/dictionary_de.json ができる（もうあれば、足りない文だけを足す）。
左の英語はそのままにして、右の "" の中に訳を書く。"" のままの文は、英語で表示される。
{0} {1} は、数や名前が入る所。消さずに、その言語の語順に合わせて動かしてよい。
"""
import ast
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
JAPANESE = re.compile("[\u3041-\u30fa\u30fc-\u30ff\u4e00-\u9fff]")
FLAG = re.compile("English|^(not )?(is_en|en|english)$|日本語")


def shape(node):
    """文の式 → 辞書に書く形の一覧。数や名前が入る所は {0} {1} にする"""
    if isinstance(node, ast.IfExp):
        return shape(node.body) + shape(node.orelse)
    if isinstance(node, ast.Subscript) and isinstance(node.value, (ast.Tuple, ast.List)):     # ("a", "b")[i]
        return [text for item in node.value.elts for text in shape(item)]
    if isinstance(node, ast.Constant):
        return [node.value] if isinstance(node.value, str) else []
    if not isinstance(node, (ast.JoinedStr, ast.BinOp)):
        return []
    parts, count = [], 0

    def _walk(n):
        nonlocal count
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            parts.append(n.value)
        elif isinstance(n, ast.JoinedStr):
            for v in n.values:
                _walk(v)
        elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            _walk(n.left)
            _walk(n.right)
        else:
            parts.append("{%d}" % count)
            count += 1

    _walk(node)
    out = ["".join(parts)]
    for n in ast.walk(node):                                # 間に入る言葉も、1つの文として訳す
        if n is not node and isinstance(n, ast.IfExp):
            out += shape(n)
    return out


def collect():
    found = {}

    def _add(texts):
        for text in texts:
            plain = re.sub(r"\{\d+\}|<[^>]+>|&nbsp;", "", text)
            if re.search("[A-Za-z]{2}", plain) and not JAPANESE.search(text) and not re.search(r"\{[A-Za-z_]", text):
                found.setdefault(text.strip(), "")

    for top in ("Core", "Tool", "Kotohori"):
        for folder, _dirs, files in os.walk(os.path.join(ROOT, top)):
            for name in sorted(files):
                if not name.endswith(".py"):
                    continue
                with open(os.path.join(folder, name), encoding="utf-8-sig") as f:
                    tree = ast.parse(f.read())
                for node in ast.walk(tree):
                    if isinstance(node, ast.Call) and ast.unparse(node.func) == "ai":      # AIだけが読む言葉は、訳さない
                        continue
                    if isinstance(node, ast.Call) and len(node.args) == 2 and ast.unparse(node.func).split(".")[-1] in ("_t", "t", "tr", "base"):
                        _add(shape(node.args[1]))
                    if isinstance(node, (ast.Tuple, ast.List, ast.Call)):      # 一覧の中の、日本語と英語の並び
                        items = node.args if isinstance(node, ast.Call) else node.elts
                        for a, b in zip(items, items[1:]):
                            if isinstance(a, ast.Constant) and isinstance(a.value, str) and JAPANESE.search(a.value) and isinstance(b, ast.Constant) and isinstance(b.value, str):
                                _add([b.value])
                            elif isinstance(a, ast.JoinedStr) and isinstance(b, ast.JoinedStr) and any(JAPANESE.search(x) for x in shape(a)):
                                _add(shape(b))
                    if isinstance(node, ast.Assign) and isinstance(node.value, ast.List) and ast.unparse(node.targets[0]).endswith("_EN"):     # 英語だけの一覧
                        _add(text for item in node.value.elts for text in shape(item))
                    if isinstance(node, ast.Dict):
                        for k, v in zip(node.keys, node.values):
                            if isinstance(k, ast.Constant) and isinstance(k.value, str) and (JAPANESE.search(k.value) or k.value == "label_en"):
                                _add(shape(v))
                    if isinstance(node, (ast.If, ast.IfExp)) and FLAG.search(ast.unparse(node.test)):   # 「英語なら」と分けた所
                        for branch in (node.body, node.orelse):
                            for part in branch if isinstance(branch, list) else [branch]:
                                inner = {id(v) for j in ast.walk(part) if isinstance(j, ast.JoinedStr) for v in ast.walk(j) if v is not j}
                                for n in ast.walk(part):
                                    if isinstance(n, (ast.Constant, ast.JoinedStr)) and id(n) not in inner:
                                        _add(line for text in shape(n) for line in ([text] if "\n" not in text else [text] + text.split("\n")))
    with open(os.path.join(HERE, "dictionary_en.json"), encoding="utf-8-sig") as f:
        for text in json.load(f).values():
            _add([text])
    return found


def main():
    if len(sys.argv) != 2 or not re.fullmatch("[a-z]{2}(_[a-z]{2})?", sys.argv[1]) or sys.argv[1] in ("ja", "en"):
        print("使い方: python translations/make_template.py de")
        return 1
    path = os.path.join(HERE, f"dictionary_{sys.argv[1]}.json")
    old = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig") as f:
            old = json.load(f)
    words = collect()
    out = dict(old)
    for text in words:
        out.setdefault(text, "")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)
    print(f"{path}\n文の数: {len(out)}　新しく足した文: {len(out) - len(old)}　まだ訳がない文: {sum(1 for v in out.values() if not v)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

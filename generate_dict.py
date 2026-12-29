# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
# generate_dict.py
import os
import sys
import json
import ast
import re
import shutil

wb_dir = os.path.dirname(os.path.abspath(__file__))
trans_dir = os.path.join(wb_dir, "translations")
json_path = os.path.join(trans_dir, "dictionary_en.json")
backup_path = json_path + ".bak"
temp_path = json_path + ".tmp"

os.makedirs(trans_dir, exist_ok=True)

# 既存辞書の読み込み（少しでも異常があれば、上書きせずに中断する）
existing_dict = {}
if os.path.exists(json_path):
    try:
        with open(json_path, "r", encoding="utf-8-sig") as f:
            existing_dict = json.load(f)
    except UnicodeDecodeError as e:
        print(f"【エラー】既存の辞書ファイルがUTF-8ではありません。UTF-8で保存し直してください。処理を中断します: {e}")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"【エラー】既存の辞書ファイルが破損しています。上書き防止のため処理を中断します: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"【エラー】既存の辞書ファイルを読み込めません。上書き防止のため処理を中断します: {e}")
        sys.exit(1)

    if not isinstance(existing_dict, dict):
        print("【エラー】既存の辞書ファイルの形式が正しくありません。上書き防止のため処理を中断します。")
        sys.exit(1)

# 句読点や全角英数、全角記号も含める正規表現
jp_char_regex = re.compile(r'[\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FFF\u3000-\u303F\uFF00-\uFFEF]')

found_words = set()

# スキャン対象ディレクトリの定義（ルート配下をすべて走査。Tool, Core を含む）
exclude_dirs = ("translations", ".git", "__pycache__", "img", "icons")
self_path = os.path.normcase(os.path.abspath(__file__))
scanned_files = set()

for root, dirs, files in os.walk(wb_dir):
    # 不要なフォルダを除外
    dirs[:] = [d for d in dirs if d not in exclude_dirs]
    for file in files:
        if not file.endswith(".py"):
            continue
        fp = os.path.join(root, file)
        # このスクリプト自身のメッセージは翻訳対象に含めない
        if os.path.normcase(os.path.abspath(fp)) == self_path:
            continue
        scanned_files.add(fp)

# ソースコードから日本語文字列を抽出
error_count = 0
for fp in sorted(scanned_files):
    try:
        with open(fp, "r", encoding="utf-8-sig") as f:
            code = f.read()

        tree = ast.parse(code)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                text = node.value.strip()
                if text and jp_char_regex.search(text):
                    found_words.add(text)

    except SyntaxError as e:
        error_count += 1
        print(f"構文エラーのためスキップ ({os.path.relpath(fp, wb_dir)}): {e}")
    except Exception as e:
        error_count += 1
        print(f"読み込みエラー ({os.path.relpath(fp, wb_dir)}): {e}")

# 既存の翻訳辞書をベースに保持し、新規検出された単語のみを追加（既存データの消失防止）
new_dict = dict(existing_dict)
new_count = 0

for word in sorted(found_words):
    if word not in new_dict:
        new_dict[word] = word  # 新規キーの初期値は原文
        new_count += 1

# 一時ファイルへ書き切ってから置き換える（書き込み途中の失敗で辞書を壊さない）
try:
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(new_dict, f, ensure_ascii=False, indent=2)
    if os.path.exists(json_path):
        shutil.copy2(json_path, backup_path)
    os.replace(temp_path, json_path)
except Exception as e:
    print(f"【エラー】辞書ファイルを保存できませんでした。元の辞書は変更していません: {e}")
    if os.path.exists(temp_path):
        try:
            os.remove(temp_path)
        except OSError:
            pass
    sys.exit(1)

print("辞書更新完了！")
print(f"・解析ファイル数: {len(scanned_files) - error_count} 件 (スキップ: {error_count} 件)")
print(f"・登録総数: {len(new_dict)} 件 (既存データを維持)")
print(f"・新規追加: {new_count} 件")
print(f"保存先: {json_path}")

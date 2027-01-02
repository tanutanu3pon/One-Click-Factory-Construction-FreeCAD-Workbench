# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2027 Hori Lab (Representative: Kenji Horishima)
# Additional terms under GPLv3 section 7 apply. See ADDITIONAL_TERMS.md.
"""
ボタンの保管。1つのボタンが1つのファイルで、書き換える前・消す前の内容を history フォルダに残す。
名前の変更、写し、寸法の組、まとめての控えもここで行う。
"""
import json
import os
import re
import time

from . import recipe
from .lang import base
from .toolspec import ToolError

KEEP = 10                                            # 1つのボタンにつき、前の内容を残す数
BUNDLE, MAX_BUTTONS = "kotohori-buttons", 500
MAX_BUNDLE = 200_000_000
OWN = ("last",)                                      # 人に渡すときに外す物（自分だけの記録）


def clean(data):
    return {k: v for k, v in data.items() if k not in OWN}


# ---------------------------------------------------------------- 控え
def _history(name):
    return os.path.join(recipe.folder(), "history", os.path.basename(recipe.path_of(name))[:-5])


def _stamps(name):
    """控えのファイル名。新しい順"""
    place = _history(name)
    if not os.path.isdir(place):
        return []
    return sorted((f for f in os.listdir(place) if re.fullmatch(r"\d{8}-\d{6}-\d{2}\.json", f)), reverse=True)


def put_aside(name):
    """今のファイルの写しを控えに残す。読めないファイルでも、そのまま残す"""
    path = recipe.path_of(name)
    if not os.path.isfile(path):
        return
    place = _history(name)
    os.makedirs(place, exist_ok=True)
    stamp, was = time.strftime("%Y%m%d-%H%M%S"), _stamps(name)
    n = int(was[0][16:-5]) + 1 if was and was[0].startswith(stamp) else 0                     # 同じ秒なら、番号を1つ進める
    with open(path, "rb") as f:
        body = f.read()
    tmp = os.path.join(place, "new.tmp")
    with open(tmp, "wb") as f:
        f.write(body)
    os.replace(tmp, os.path.join(place, f"{stamp}-{n:02d}.json"))
    for old in _stamps(name)[KEEP:]:
        os.remove(os.path.join(place, old))


def versions(name):
    """[(ファイル名, 見せる日時, 寸法の説明), ...]。新しい順。読めない控えは出さない"""
    out = []
    for f in _stamps(name):
        try:
            data = recipe.read(os.path.join(_history(name), f))
        except ToolError:
            continue
        when = f"{f[:4]}-{f[4:6]}-{f[6:8]} {f[9:11]}:{f[11:13]}"
        out.append((f, when, base("、", ", ").join(f"{i['name']} {i['default']:g}" for i in data["inputs"])))
    return out


def go_back(name, stamp):
    """選んだ控えに戻す。今の内容も控えに残るので、もう一度戻せる"""
    if stamp not in _stamps(name):
        raise ToolError(base("その控えが見つかりません。", "That earlier version was not found."))
    data = dict(recipe.read(os.path.join(_history(name), stamp)), name=name)
    recipe.save(data)
    return data


def deleted():
    """消したボタンの名前。控えがあって、今は無い物"""
    place, out = os.path.join(recipe.folder(), "history"), []
    for f in sorted(os.listdir(place)) if os.path.isdir(place) else []:
        try:
            if not os.path.exists(recipe.path_of(f)) and versions(f):
                out.append(f)
        except ToolError:
            continue
    return out


# ---------------------------------------------------------------- 整理
def _taken(name):
    return ToolError(base(f"「{name}」というボタンはもうあります。別の名前にしてください。", f"A button named \"{name}\" already exists. Choose another name."))


def rename(old, new):
    """名前を変える。控えも一緒に移す"""
    new = new.strip()
    data, src, dst = recipe.load(old), recipe.path_of(old), recipe.path_of(new)
    if new == old:
        return data
    case = os.path.normcase(src) == os.path.normcase(dst)        # Windowsでは、大文字と小文字だけの違いは同じファイル
    if os.path.exists(dst) and not case:
        raise _taken(new)
    was, now = _history(old), _history(new)
    data["name"] = new
    recipe.write(data, dst)
    if not case:
        os.remove(src)
        if os.path.isdir(was):
            os.makedirs(now, exist_ok=True)
            for f in os.listdir(was):
                os.replace(os.path.join(was, f), os.path.join(now, f))
            os.rmdir(was)
    return data


def free_name(name):
    """使われていない名前。「皿」があれば「皿 2」"""
    n, out = 2, name
    while os.path.exists(recipe.path_of(out)):
        out = f"{name[:36]} {n}"
        n += 1
    return out


def copy(name):
    data = dict(clean(recipe.load(name)), name=free_name(name))
    recipe.save(data)
    return data


def describe(name, group, note):
    """分類とメモを付ける。空なら外す"""
    data = recipe.load(name)
    for key, text in (("group", recipe.plain(" ".join(group.split()), recipe.MAX_GROUP)), ("note", recipe.plain(note, recipe.MAX_NOTE))):
        data.pop(key, None)
        if text:
            data[key] = text
    recipe.save(data, keep=False)
    return data


def groups(buttons):
    return sorted({b["group"] for b in buttons if b.get("group")})


def find(buttons, words="", group=""):
    """名前・分類・メモ・寸法の名前に、全部の言葉が入っている物"""
    words, out = words.casefold().split(), []
    for b in buttons:
        text = [b["name"], b.get("group", ""), b.get("note", "")] + [i["name"] for i in b["inputs"]] + [s["name"] for s in b.get("sets", [])]
        if all(w in " ".join(text).casefold() for w in words) and group in ("", b.get("group")):
            out.append(b)
    return out


# ---------------------------------------------------------------- 寸法の組
def title_of(text):
    return recipe.plain(" ".join(text.split()), recipe.MAX_GROUP)


def add_set(name, title, values):
    """寸法に名前を付けて残す。同じ名前なら入れ替える"""
    data, title = recipe.load(name), title_of(title)
    if not title:
        raise ToolError(base("寸法の組に名前を付けてください。", "Give the set of sizes a name."))
    one, rows = {"name": title, "values": recipe.fill(data, values)}, data.get("sets", [])
    at = next((n for n, s in enumerate(rows) if s["name"] == title), len(rows))
    if at >= recipe.MAX_SETS:
        raise ToolError(base(f"寸法の組は {recipe.MAX_SETS} 個までです。", f"You can keep up to {recipe.MAX_SETS} sets of sizes."))
    rows[at:at + 1] = [one]
    data["sets"] = rows
    recipe.save(data, keep=False)
    return data


def drop_set(name, title):
    data = recipe.load(name)
    data["sets"] = [s for s in data.get("sets", []) if s["name"] != title]
    recipe.save(data, keep=False)
    return data


def set_values(data, title):
    for s in data.get("sets", []):
        if s["name"] == title:
            return dict(s["values"])
    raise ToolError(base(f"「{title}」という寸法の組はありません。", f"There is no set of sizes named \"{title}\"."))


def remember(name, values):
    """次に開いたときのために、使った寸法を書いておく。書けなくても困らない"""
    try:
        recipe.save(dict(recipe.load(name), last=values), keep=False)
    except (ToolError, OSError):
        pass


# ---------------------------------------------------------------- 渡す・まとめて控える
def write_all(path):
    """全部のボタンを1つのファイルに書く。書いた数を返す"""
    buttons = [clean(b) for b in recipe.load_all()[0]]
    if not buttons:
        raise ToolError(base("まだボタンがありません。", "There are no buttons yet."))
    recipe.write({"kind": BUNDLE, "version": 1, "buttons": buttons}, path)
    return len(buttons)


def read_any(path):
    """1つのボタンのファイルでも、まとめた控えでも読む。[ボタン, ...] を返す"""
    bad = ToolError(base("ボタンのファイルを読めませんでした。", "The button file could not be read."))
    try:
        if os.path.getsize(path) > MAX_BUNDLE:
            raise ToolError(base("ファイルが大きすぎます。", "The file is too large."))
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError, RecursionError):
        raise bad
    if not isinstance(data, dict) or data.get("kind") != BUNDLE:
        return [clean(recipe.check(data))]
    rows = data.get("buttons")
    if data.get("version") != 1 or not isinstance(rows, list) or not 1 <= len(rows) <= MAX_BUTTONS:
        raise bad
    return [clean(recipe.check(r)) for r in rows]


def clashes(buttons):
    """もうあって、中身も違う物の名前"""
    out = []
    for b in buttons:
        if os.path.exists(recipe.path_of(b["name"])):
            try:
                if clean(recipe.load(b["name"])) == clean(b):
                    continue
            except ToolError:                        # 今あるファイルが読めないときは、違う物として扱う
                pass
            out.append(b["name"])
    return out


def take(buttons, both=False):
    """取り込む。both なら、同じ名前の物は別の名前で足す。取り込んだ名前を返す"""
    for b in buttons:                                # 1つでも名前が使えなければ、どれも書かない
        recipe.path_of(b["name"])
    differ, out = set(clashes(buttons)), []
    for b in buttons:
        b = clean(b)
        if b["name"] in differ and both:
            b["name"] = free_name(b["name"])
        elif b["name"] not in differ and os.path.exists(recipe.path_of(b["name"])):
            out.append(b["name"])                    # 同じ物がもうある
            continue
        recipe.save(b)
        out.append(b["name"])
    return out
